// Geth runs one signed transaction on one allocation per line, with pinned geth. The lines are those of ../eels.py and of
// ../../state/revm. A refusal has the test suite's name where one exists. A limit of this program is never `invalid`.
package main

import (
	"bufio"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"math/big"
	"os"
	"runtime/debug"
	"slices"
	"strings"

	"github.com/ethereum/go-ethereum/common"
	"github.com/ethereum/go-ethereum/common/hexutil"
	"github.com/ethereum/go-ethereum/consensus/misc/eip4844"
	"github.com/ethereum/go-ethereum/core"
	"github.com/ethereum/go-ethereum/core/rawdb"
	"github.com/ethereum/go-ethereum/core/state"
	"github.com/ethereum/go-ethereum/core/tracing"
	"github.com/ethereum/go-ethereum/core/types"
	"github.com/ethereum/go-ethereum/core/vm"
	"github.com/ethereum/go-ethereum/params"
	"github.com/ethereum/go-ethereum/triedb"
	"github.com/ethereum/go-ethereum/triedb/hashdb"
	"github.com/holiman/uint256"
)

const chainID = 1

// The forks in order, named as in ../generate.py. ConstantinopleFix is Petersburg.
var forks = []string{"Frontier", "Homestead", "TangerineWhistle", "SpuriousDragon", "Byzantium", "ConstantinopleFix", "Istanbul", "Berlin",
	"London", "Paris", "Shanghai", "Cancun", "Prague", "Osaka", "Amsterdam"}

// names holds the test suite's name of each refusal that has one.
var names = []struct {
	err  error
	name string
}{
	{core.ErrNonceTooLow, "NONCE_MISMATCH_TOO_LOW"}, {core.ErrNonceTooHigh, "NONCE_MISMATCH_TOO_HIGH"}, {core.ErrNonceMax, "NONCE_IS_MAX"},
	{core.ErrGasLimitTooHigh, "GAS_LIMIT_EXCEEDS_MAXIMUM"}, {core.ErrSenderNoEOA, "SENDER_NOT_EOA"},
	{core.ErrTipAboveFeeCap, "PRIORITY_GREATER_THAN_MAX_FEE_PER_GAS"}, {core.ErrFeeCapTooLow, "INSUFFICIENT_MAX_FEE_PER_GAS"},
	{core.ErrMissingBlobHashes, "TYPE_3_TX_ZERO_BLOBS"}, {core.ErrTooManyBlobs, "TYPE_3_TX_BLOB_COUNT_EXCEEDED"},
	{core.ErrBlobFeeCapTooLow, "INSUFFICIENT_MAX_FEE_PER_BLOB_GAS"}, {core.ErrEmptyAuthList, "TYPE_4_EMPTY_AUTHORIZATION_LIST"},
	{vm.ErrMaxInitCodeSizeExceeded, "INITCODE_SIZE_EXCEEDED"}, {core.ErrGasLimitReached, "GAS_ALLOWANCE_EXCEEDED"},
	{core.ErrInsufficientFunds, "INSUFFICIENT_ACCOUNT_FUNDS"}, {core.ErrInsufficientFundsForTransfer, "INSUFFICIENT_ACCOUNT_FUNDS"},
	{core.ErrIntrinsicGas, "INTRINSIC_GAS_TOO_LOW"}, {core.ErrFloorDataGas, "INTRINSIC_GAS_BELOW_FLOOR_GAS_COST"},
	{types.ErrInvalidSig, "INVALID_SIGNATURE_VRS"}, {types.ErrInvalidYParity, "INVALID_SIGNATURE_VRS"}, {types.ErrInvalidChainId, "INVALID_CHAINID"},
}

type Account struct {
	Nonce   string            `json:"nonce"`
	Balance string            `json:"balance"`
	Code    string            `json:"code"`
	Storage map[string]string `json:"storage"`
}

type Case struct {
	ID   string `json:"id"`
	Fork string `json:"fork"`
	Env  struct {
		Coinbase   string  `json:"currentCoinbase"`
		GasLimit   string  `json:"currentGasLimit"`
		Number     string  `json:"currentNumber"`
		Timestamp  string  `json:"currentTimestamp"`
		Difficulty string  `json:"currentDifficulty"`
		Random     *string `json:"currentRandom"`
		BaseFee    *string `json:"currentBaseFee"`
		ExcessBlob *string `json:"currentExcessBlobGas"`
		Slot       *string `json:"slotNumber"`
	} `json:"env"`
	Pre map[string]Account `json:"pre"`
	Tx  string             `json:"txbytes"`
}

type Log struct {
	Address string        `json:"address"`
	Topics  []common.Hash `json:"topics"`
	Data    hexutil.Bytes `json:"data"`
}

type Reply struct {
	ID      string             `json:"id"`
	Status  string             `json:"status"`
	Output  hexutil.Bytes      `json:"output"`
	GasUsed uint64             `json:"gasUsed"`
	Success bool               `json:"success"`
	Logs    []Log              `json:"logs"`
	Post    map[string]Account `json:"post"`
}

// Stop is why a case has no accepted result.
type Stop struct {
	ID     string `json:"id"`
	Status string `json:"status"`
	Reason string `json:"reason"`
}

func (s Stop) Error() string { return s.Reason }

func unsupported(format string, args ...any) error {
	return Stop{Status: "unsupported", Reason: fmt.Sprintf(format, args...)}
}

func invalid(err error) error {
	for _, n := range names {
		if errors.Is(err, n.err) {
			return Stop{Status: "invalid", Reason: n.name}
		}
	}
	// These have a message and no error value.
	for text, name := range map[string]string{"invalid hash version": "TYPE_3_TX_INVALID_BLOB_VERSIONED_HASH", "recovery failed": "INVALID_SIGNATURE_VRS",
		"common.Address, decoding into (types.BlobTx).To":    "TYPE_3_TX_CONTRACT_CREATION",
		"common.Address, decoding into (types.SetCodeTx).To": "TYPE_4_TX_CONTRACT_CREATION"} {
		if strings.Contains(err.Error(), text) {
			return Stop{Status: "invalid", Reason: name}
		}
	}
	return Stop{Status: "invalid", Reason: err.Error()}
}

func data(s, what string) ([]byte, error) {
	digits, ok := strings.CutPrefix(s, "0x")
	b, err := hex.DecodeString(digits)
	if !ok || err != nil {
		return nil, fmt.Errorf("%s: %q is not 0x bytes", what, s)
	}
	return b, nil
}

func address(s, what string) (common.Address, error) {
	b, err := data(s, what)
	if err == nil && len(b) != 20 {
		err = fmt.Errorf("%s: not 20 bytes", what)
	}
	return common.BytesToAddress(b), err
}

func number(s, what string) (*uint256.Int, error) {
	b, err := data(s, what)
	if err != nil {
		return nil, err
	}
	if len(b) > 32 {
		return nil, unsupported("%s: over 256 bits", what)
	}
	return new(uint256.Int).SetBytes(b), nil
}

func small(s, what string) (uint64, error) {
	v, err := number(s, what)
	if err == nil && !v.IsUint64() {
		err = unsupported("%s: over 64 bits", what)
	}
	if err != nil {
		return 0, err
	}
	return v.Uint64(), nil
}

// rulesOf activates every fork up to the named one.
func rulesOf(fork string) (*params.ChainConfig, bool, error) {
	last := slices.Index(forks, fork)
	if last < 0 {
		return nil, false, unsupported("fork %s", fork)
	}
	block := func(name string) *big.Int {
		if slices.Index(forks, name) <= last {
			return new(big.Int)
		}
		return nil
	}
	time := func(name string) *uint64 {
		if slices.Index(forks, name) <= last {
			return new(uint64)
		}
		return nil
	}
	return &params.ChainConfig{ChainID: big.NewInt(chainID), HomesteadBlock: block("Homestead"), EIP150Block: block("TangerineWhistle"),
		EIP155Block: block("SpuriousDragon"), EIP158Block: block("SpuriousDragon"), ByzantiumBlock: block("Byzantium"),
		ConstantinopleBlock: block("ConstantinopleFix"), PetersburgBlock: block("ConstantinopleFix"), IstanbulBlock: block("Istanbul"),
		BerlinBlock: block("Berlin"), LondonBlock: block("London"), TerminalTotalDifficulty: new(big.Int), ShanghaiTime: time("Shanghai"),
		CancunTime: time("Cancun"), PragueTime: time("Prague"), OsakaTime: time("Osaka"), BPO2Time: time("Amsterdam"), AmsterdamTime: time("Amsterdam"),
		BlobScheduleConfig: &params.BlobScheduleConfig{Cancun: params.DefaultCancunBlobConfig, Prague: params.DefaultPragueBlobConfig,
			BPO2: params.DefaultBPO2BlobConfig}}, slices.Index(forks, "Paris") <= last, nil
}

func load(pre map[string]Account) (*state.StateDB, state.Database, error) {
	db := state.NewDatabase(triedb.NewDatabase(rawdb.NewMemoryDatabase(), &triedb.Config{Preimages: true, HashDB: hashdb.Defaults}), nil)
	s, err := state.New(types.EmptyRootHash, db)
	if err != nil {
		return nil, nil, err
	}
	for name, a := range pre {
		at, err0 := address(name, "pre address")
		nonce, err1 := small(a.Nonce, "pre nonce")
		funds, err2 := number(a.Balance, "pre balance")
		code, err3 := data(a.Code, "pre code")
		if err := errors.Join(err0, err1, err2, err3); err != nil {
			return nil, nil, err
		}
		s.CreateAccount(at)
		s.SetCode(at, code, tracing.CodeChangeUnspecified)
		s.SetNonce(at, nonce, tracing.NonceChangeUnspecified)
		s.SetBalance(at, funds, tracing.BalanceChangeUnspecified)
		for k, v := range a.Storage {
			key, err1 := number(k, "slot")
			value, err2 := number(v, "slot value")
			if err := errors.Join(err1, err2); err != nil {
				return nil, nil, err
			}
			s.SetState(at, key.Bytes32(), value.Bytes32())
		}
	}
	// Commit without any rules, which keeps empty accounts, and reopen, so that everything starts cold.
	root, err := s.Commit(params.Rules{}, 0)
	if err != nil {
		return nil, nil, err
	}
	s, err = state.New(root, db)
	return s, db, err
}

// allocation reads the state back out of a committed trie, not from the live objects.
func allocation(s *state.StateDB, db state.Database, rules params.Rules) (map[string]Account, error) {
	root, err := s.Commit(rules, 1)
	if err != nil {
		return nil, err
	}
	reopened, err := state.New(root, db)
	if err != nil {
		return nil, err
	}
	out := map[string]Account{}
	for name, a := range reopened.RawDump(nil).Accounts {
		funds, ok := new(big.Int).SetString(a.Balance, 10)
		if !common.IsHexAddress(name) || !ok {
			return nil, fmt.Errorf("unreadable account %s", name)
		}
		slots := map[string]string{}
		for k, v := range a.Storage {
			slots[k.Hex()] = "0x" + v
		}
		out[strings.ToLower(name)] = Account{quantity(new(big.Int).SetUint64(a.Nonce)), quantity(funds), hexutil.Encode(a.Code), slots}
	}
	return out, nil
}

func quantity(v *big.Int) string {
	if v.Sign() == 0 {
		return "0x00"
	}
	return hexutil.Encode(v.Bytes())
}

func execute(line []byte) (reply *Reply, err error) {
	defer func() {
		if r := recover(); r != nil {
			fmt.Fprintf(os.Stderr, "geth: %v\n%s", r, debug.Stack())
			err = errors.New("panic in geth, see stderr")
		}
	}()
	var c Case
	d := json.NewDecoder(strings.NewReader(string(line)))
	d.DisallowUnknownFields()
	if err := d.Decode(&c); err != nil {
		return nil, err
	}
	config, merged, err := rulesOf(c.Fork)
	if err != nil {
		return nil, err
	}
	e := c.Env
	optional := func(s *string) string {
		if s == nil {
			return "0x"
		}
		return *s
	}
	coinbase, err1 := address(e.Coinbase, "coinbase")
	limit, err2 := small(e.GasLimit, "gas limit")
	height, err3 := small(e.Number, "number")
	time, err4 := small(e.Timestamp, "timestamp")
	difficulty, err5 := number(e.Difficulty, "difficulty")
	random, err6 := number(optional(e.Random), "random")
	base, err7 := number(optional(e.BaseFee), "base fee")
	excess, err8 := small(optional(e.ExcessBlob), "excess blob gas")
	slot, err9 := small(optional(e.Slot), "slot number")
	raw, err10 := data(c.Tx, "transaction")
	if err := errors.Join(err1, err2, err3, err4, err5, err6, err7, err8, err9, err10); err != nil {
		return nil, err
	}
	block := vm.BlockContext{CanTransfer: core.CanTransfer, Transfer: core.Transfer, Coinbase: coinbase, GasLimit: limit,
		BlockNumber: new(big.Int).SetUint64(height), Time: time, Difficulty: difficulty.ToBig(), SlotNum: slot, CostPerStateByte: params.CostPerStateByte}
	rules := config.Rules(block.BlockNumber, merged, time)
	for _, f := range []struct {
		name  string
		field *string
		has   bool
	}{{"currentRandom", e.Random, merged}, {"currentBaseFee", e.BaseFee, rules.IsLondon}, {"currentExcessBlobGas", e.ExcessBlob, rules.IsCancun},
		{"slotNumber", e.Slot, rules.IsAmsterdam}} {
		if (f.field != nil) != f.has {
			return nil, fmt.Errorf("%s: wrong for %s", f.name, c.Fork)
		}
	}
	if merged {
		hash := common.Hash(random.Bytes32())
		block.Random = &hash
	}
	if rules.IsLondon {
		block.BaseFee = base.ToBig()
	}
	most := 0
	if rules.IsCancun {
		block.BlobBaseFee = eip4844.CalcBlobFee(config, &types.Header{Time: time, ExcessBlobGas: &excess})
		most = eip4844.MaxBlobsPerBlock(config, time)
	}
	asked := false
	block.GetHash = func(uint64) common.Hash { asked = true; return common.Hash{} }

	s, db, err := load(c.Pre)
	if err != nil {
		return nil, err
	}
	var tx types.Transaction
	if err := tx.UnmarshalBinary(raw); err != nil {
		// Geth's integers are narrower than the protocol's, so this is not a verdict.
		if text := err.Error(); strings.Contains(text, "too long for uint") || strings.Contains(text, "uint overflow") || strings.Contains(text, "larger than 256 bits") {
			return nil, unsupported("transaction decode: %v", err)
		}
		if errors.Is(err, types.ErrInvalidSig) || errors.Is(err, types.ErrInvalidYParity) {
			return nil, invalid(err)
		}
		return nil, invalid(fmt.Errorf("transaction decode: %w", err))
	}
	message, err := core.TransactionToMessage(&tx, types.MakeSigner(config, block.BlockNumber, time), block.BaseFee)
	if errors.Is(err, core.ErrFeeCapVeryHigh) || errors.Is(err, core.ErrTipVeryHigh) || err != nil && strings.Contains(err.Error(), "exceeds 256 bits") {
		return nil, unsupported("%v", err)
	}
	if errors.Is(err, types.ErrTxTypeNotSupported) {
		return nil, Stop{Status: "invalid", Reason: fmt.Sprintf("TYPE_%d_TX_PRE_FORK", tx.Type())}
	}
	if err != nil {
		return nil, invalid(err)
	}
	// Geth checks this limit when it validates the body of a block.
	if len(tx.BlobHashes()) > most {
		return nil, invalid(core.ErrTooManyBlobs)
	}
	s.SetTxContext(tx.Hash(), 0, 1)
	result, err := core.ApplyMessage(vm.NewEVM(block, s, config, vm.Config{}), message, core.NewGasPool(limit))
	if asked {
		return nil, unsupported("BLOCKHASH of a block that is not in the input")
	}
	if err != nil {
		return nil, invalid(err)
	}
	s.Finalise(rules)
	if errors.Is(result.Err, vm.ErrCodeStoreOutOfGas) && !rules.IsHomestead {
		// The contract stays, without code, and no receipt has a status yet. The specification calls it a success without output.
		result.Err, result.ReturnData = nil, nil
	}
	reply = &Reply{ID: c.ID, Status: "accepted", Output: result.ReturnData, GasUsed: result.UsedGas, Success: !result.Failed(), Logs: []Log{}}
	if result.Failed() && !errors.Is(result.Err, vm.ErrExecutionReverted) {
		// Only a revert gives output. Geth also keeps the code that a creation could not deploy.
		reply.Output = nil
	}
	for _, l := range s.GetLogs(tx.Hash()) {
		if l.Topics == nil {
			l.Topics = []common.Hash{}
		}
		reply.Logs = append(reply.Logs, Log{hexutil.Encode(l.Address[:]), l.Topics, l.Data})
	}
	reply.Post, err = allocation(s, db, rules)
	if wipesStorageOnly(err, c.Pre) {
		return nil, unsupported("the storage of an account without nonce and code would be wiped")
	}
	return reply, err
}

// wipesStorageOnly is Geth's refusal, from Cancun on, to end a new contract at an address that had only storage. Issue 111 asks what
// is right there. With a nonce or code the same error would be a fault of Geth.
func wipesStorageOnly(err error, pre map[string]Account) bool {
	for name, a := range pre {
		if err != nil && err.Error() == fmt.Sprintf("unexpected storage wiping, %x", common.HexToAddress(name)) {
			nonce, _ := small(a.Nonce, "")
			return nonce == 0 && a.Code == "0x"
		}
	}
	return false
}

func main() {
	in, out := bufio.NewReaderSize(os.Stdin, 1<<20), bufio.NewWriter(os.Stdout)
	defer out.Flush()
	enc := json.NewEncoder(out)
	for {
		line, end := in.ReadBytes('\n')
		if len(strings.TrimSpace(string(line))) > 0 {
			var reply any
			accepted, err := execute(line)
			reply = accepted
			if err != nil {
				var id struct{ ID string }
				json.Unmarshal(line, &id)
				stop := Stop{Status: "error", Reason: err.Error()}
				errors.As(err, &stop)
				stop.ID = id.ID
				reply = stop
			}
			if err := enc.Encode(reply); err != nil {
				fmt.Fprintln(os.Stderr, "geth:", err)
				os.Exit(1)
			}
		}
		if end != nil {
			return
		}
	}
}
