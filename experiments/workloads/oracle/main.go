// Oracle replays one workload file through pinned geth and prints what geth decided.
// It uses geth's own message transition with an explicit sender, so nothing is signed. It takes no timings.
package main

import (
	"bytes"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math/big"
	"os"
	"runtime/debug"
	"strings"

	"github.com/ethereum/go-ethereum/common"
	"github.com/ethereum/go-ethereum/common/hexutil"
	"github.com/ethereum/go-ethereum/core"
	"github.com/ethereum/go-ethereum/core/rawdb"
	"github.com/ethereum/go-ethereum/core/state"
	"github.com/ethereum/go-ethereum/core/tracing"
	"github.com/ethereum/go-ethereum/core/types"
	"github.com/ethereum/go-ethereum/core/vm"
	"github.com/ethereum/go-ethereum/params"
	"github.com/ethereum/go-ethereum/trie"
	"github.com/ethereum/go-ethereum/triedb"
	"github.com/ethereum/go-ethereum/triedb/hashdb"
	"github.com/holiman/uint256"
)

const gethModule, gethVersion = "github.com/ethereum/go-ethereum", "v1.17.12"

type Account struct {
	Nonce   string            `json:"nonce"`
	Balance string            `json:"balance"`
	Code    string            `json:"code"`
	Storage map[string]string `json:"storage"`
}

type Env struct {
	Coinbase   string `json:"currentCoinbase"`
	GasLimit   string `json:"currentGasLimit"`
	Number     string `json:"currentNumber"`
	Timestamp  string `json:"currentTimestamp"`
	Random     string `json:"currentRandom"`
	Difficulty string `json:"currentDifficulty"`
	BaseFee    string `json:"currentBaseFee"`
	ExcessBlob string `json:"currentExcessBlobGas"`
}

type Row struct {
	ID   string             `json:"id"`
	Fork string             `json:"fork"`
	Env  Env                `json:"env"`
	Pre  map[string]Account `json:"pre"`
	Tx   struct {
		Type       *int              `json:"type"`
		Sender     string            `json:"sender"`
		Nonce      string            `json:"nonce"`
		GasLimit   string            `json:"gasLimit"`
		To         string            `json:"to"`
		Value      string            `json:"value"`
		Data       string            `json:"data"`
		MaxFee     string            `json:"maxFeePerGas"`
		Priority   string            `json:"maxPriorityFeePerGas"`
		AccessList []json.RawMessage `json:"accessList"`
	} `json:"tx"`
}

type Log struct {
	Address string   `json:"address"`
	Topics  []string `json:"topics"`
	Data    string   `json:"data"`
}

// Reply is the bevm.tx_accepted shape plus the two values a block header or receipt would commit to.
type Reply struct {
	ID                string             `json:"id"`
	Status            string             `json:"status"`
	Output            string             `json:"output"`
	GasUsed           uint64             `json:"gasUsed"`
	Success           bool               `json:"success"`
	Logs              []Log              `json:"logs"`
	Post              map[string]Account `json:"post"`
	CumulativeGasUsed uint64             `json:"cumulativeGasUsed"`
	StateRoot         string             `json:"stateRoot"`
}

type Summary struct {
	Witness       string `json:"witness"`
	Fork          string `json:"fork"`
	Transactions  int    `json:"transactions"`
	GasUsed       uint64 `json:"gasUsed"`
	GasLimitSum   uint64 `json:"gasLimitSum"`
	BlockGasLimit uint64 `json:"blockGasLimit"`
	PreStateRoot  string `json:"preStateRoot"`
	StateRoot     string `json:"stateRoot"`
	ReceiptsRoot  string `json:"receiptsRoot"`
	LogsBloom     string `json:"logsBloom"`
}

type Witness struct {
	Replies []Reply
	Summary Summary
}

func data(s, what string) ([]byte, error) {
	if !strings.HasPrefix(s, "0x") {
		return nil, fmt.Errorf("%s: %q is not 0x bytes", what, s)
	}
	b, err := hex.DecodeString(s[2:])
	if err != nil {
		return nil, fmt.Errorf("%s: %w", what, err)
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

// number reads both spellings: `0x` as a transaction zero and odd-length prestate quantities.
func number(s, what string) (*uint256.Int, error) {
	if len(s)%2 == 1 && len(s) > 2 {
		s = "0x0" + s[2:]
	}
	b, err := data(s, what)
	if err != nil {
		return nil, err
	}
	if len(b) > 32 {
		return nil, fmt.Errorf("%s: over 256 bits", what)
	}
	return new(uint256.Int).SetBytes(b), nil
}

func small(s, what string) (uint64, error) {
	v, err := number(s, what)
	if err == nil && !v.IsUint64() {
		err = fmt.Errorf("%s: over 64 bits", what)
	}
	if err != nil {
		return 0, err
	}
	return v.Uint64(), nil
}

func read(in io.Reader) ([]Row, error) {
	d := json.NewDecoder(in)
	d.DisallowUnknownFields()
	var rows []Row
	seen := map[string]bool{}
	for {
		var r Row
		if err := d.Decode(&r); errors.Is(err, io.EOF) {
			break
		} else if err != nil {
			return nil, fmt.Errorf("row %d: %w", len(rows)+1, err)
		}
		switch {
		case r.ID == "" || seen[r.ID]:
			return nil, fmt.Errorf("row %d: missing or repeated id", len(rows)+1)
		case r.Fork != "Osaka":
			return nil, fmt.Errorf("%s: fork is not Osaka", r.ID)
		case r.Tx.Type == nil || *r.Tx.Type != 0 || r.Tx.AccessList == nil || len(r.Tx.AccessList) != 0:
			return nil, fmt.Errorf("%s: only type 0 with an empty access list is in scope", r.ID)
		case r.Tx.MaxFee != r.Tx.Priority:
			return nil, fmt.Errorf("%s: a type 0 transaction has one gas price", r.ID)
		case r.Pre == nil || (len(rows) > 0) != (len(r.Pre) == 0):
			return nil, fmt.Errorf("%s: only the first row carries the prestate", r.ID)
		case len(rows) > 0 && r.Env != rows[0].Env:
			return nil, fmt.Errorf("%s: environment differs within the block", r.ID)
		}
		seen[r.ID] = true
		rows = append(rows, r)
	}
	if len(rows) == 0 {
		return nil, errors.New("no transactions")
	}
	return rows, nil
}

func load(pre map[string]Account) (*state.StateDB, state.Database, common.Hash, error) {
	fail := func(err error) (*state.StateDB, state.Database, common.Hash, error) {
		return nil, nil, common.Hash{}, err
	}
	db := state.NewDatabase(triedb.NewDatabase(rawdb.NewMemoryDatabase(), &triedb.Config{Preimages: true, HashDB: hashdb.Defaults}), nil)
	s, err := state.New(types.EmptyRootHash, db)
	if err != nil {
		return fail(err)
	}
	seen := map[common.Address]bool{}
	for name, a := range pre {
		at, err := address(name, "pre address")
		if err != nil {
			return fail(err)
		}
		if seen[at] || a.Storage == nil {
			return fail(fmt.Errorf("%s: repeated account or no storage", name))
		}
		seen[at] = true
		nonce, err1 := small(a.Nonce, "pre nonce")
		funds, err2 := number(a.Balance, "pre balance")
		code, err3 := data(a.Code, "pre code")
		if err := errors.Join(err1, err2, err3); err != nil {
			return fail(err)
		}
		s.SetCode(at, code, tracing.CodeChangeUnspecified)
		s.SetNonce(at, nonce, tracing.NonceChangeUnspecified)
		s.SetBalance(at, funds, tracing.BalanceChangeUnspecified)
		for k, v := range a.Storage {
			key, err1 := number(k, "slot")
			value, err2 := number(v, "slot value")
			if err := errors.Join(err1, err2); err != nil {
				return fail(err)
			}
			s.SetState(at, key.Bytes32(), value.Bytes32())
		}
	}
	// Commit and reopen so the first transaction starts from clean, cold state.
	root, err := s.Commit(params.Rules{}, 0)
	if err != nil {
		return fail(err)
	}
	s, err = state.New(root, db)
	return s, db, root, err
}

// allocation reads the state back out of a committed trie, not from the live execution objects.
func allocation(s *state.StateDB, db state.Database, rules params.Rules) (map[string]Account, common.Hash, error) {
	root, err := s.Copy().Commit(rules, 1)
	if err != nil {
		return nil, root, err
	}
	reopened, err := state.New(root, db)
	if err != nil {
		return nil, root, err
	}
	out := map[string]Account{}
	for name, a := range reopened.RawDump(nil).Accounts {
		if !common.IsHexAddress(name) {
			return nil, root, fmt.Errorf("no address preimage for %s", name)
		}
		funds, ok := new(big.Int).SetString(a.Balance, 10)
		if !ok {
			return nil, root, fmt.Errorf("%s: unreadable balance", name)
		}
		slots := map[string]string{}
		for k, v := range a.Storage {
			slots[k.Hex()] = "0x" + v
		}
		out[strings.ToLower(name)] = Account{quantity(new(big.Int).SetUint64(a.Nonce)), quantity(funds), hexutil.Encode(a.Code), slots}
	}
	return out, root, nil
}

func quantity(v *big.Int) string {
	if v.Sign() == 0 {
		return "0x00"
	}
	return hexutil.Encode(v.Bytes())
}

func run(in io.Reader) (*Witness, error) {
	rows, err := read(in)
	if err != nil {
		return nil, err
	}
	e := rows[0].Env
	coinbase, err1 := address(e.Coinbase, "coinbase")
	limit, err2 := small(e.GasLimit, "gas limit")
	height, err3 := small(e.Number, "number")
	time, err4 := small(e.Timestamp, "timestamp")
	random, err5 := number(e.Random, "random")
	difficulty, err6 := number(e.Difficulty, "difficulty")
	base, err7 := number(e.BaseFee, "base fee")
	excess, err8 := number(e.ExcessBlob, "excess blob gas")
	if err := errors.Join(err1, err2, err3, err4, err5, err6, err7, err8); err != nil {
		return nil, err
	}
	if !difficulty.IsZero() || !excess.IsZero() {
		return nil, errors.New("difficulty and excess blob gas must be zero")
	}
	config := params.MergedTestChainConfig
	rules := config.Rules(new(big.Int).SetUint64(height), true, time)
	if !rules.IsOsaka || rules.IsAmsterdam || config.ChainID.Cmp(big.NewInt(1)) != 0 {
		return nil, errors.New("geth did not select Osaka on chain 1")
	}
	s, db, before, err := load(rows[0].Pre)
	if err != nil {
		return nil, err
	}
	prevrandao, asked := common.Hash(random.Bytes32()), false
	evm := vm.NewEVM(vm.BlockContext{
		CanTransfer: core.CanTransfer, Transfer: core.Transfer,
		GetHash:  func(uint64) common.Hash { asked = true; return common.Hash{} },
		Coinbase: coinbase, GasLimit: limit, BlockNumber: new(big.Int).SetUint64(height), Time: time,
		Difficulty: new(big.Int), BaseFee: base.ToBig(), BlobBaseFee: big.NewInt(1), Random: &prevrandao,
	}, s, config, vm.Config{})
	pool := core.NewGasPool(limit)
	w := &Witness{}
	var receipts types.Receipts
	var limits uint64
	for i, r := range rows {
		t := r.Tx
		from, err1 := address(t.Sender, "sender")
		to, err2 := address(t.To, "to")
		nonce, err3 := small(t.Nonce, "nonce")
		gas, err4 := small(t.GasLimit, "gas limit")
		value, err5 := number(t.Value, "value")
		input, err6 := data(t.Data, "data")
		price, err7 := number(t.MaxFee, "gas price")
		if err := errors.Join(err1, err2, err3, err4, err5, err6, err7); err != nil {
			return nil, fmt.Errorf("%s: %w", r.ID, err)
		}
		// Logs are filed by transaction hash. R and S only keep unsigned hashes distinct: they are not a signature.
		tx := types.NewTx(&types.LegacyTx{Nonce: nonce, GasPrice: price.ToBig(), Gas: gas, To: &to, Value: value.ToBig(), Data: input,
			V: new(big.Int), R: from.Big(), S: big.NewInt(int64(i + 1))})
		s.SetTxContext(tx.Hash(), i, uint32(i+1))
		// The unexported skip flags stay false, so geth checks nonce, code-free sender, balance, fee, gas cap and block gas.
		result, err := core.ApplyMessage(evm, &core.Message{From: from, To: &to, Nonce: nonce, Value: value, GasLimit: gas,
			GasPrice: price, GasFeeCap: price, GasTipCap: price, Data: input}, pool)
		if err != nil {
			return nil, fmt.Errorf("%s: %w", r.ID, err)
		}
		if asked {
			return nil, fmt.Errorf("%s: BLOCKHASH is not modelled", r.ID)
		}
		s.Finalise(rules)
		receipt := core.MakeReceipt(result, s, tx, pool.CumulativeUsed(), nil)
		receipts = append(receipts, receipt)
		limits += gas
		post, committed, err := allocation(s, db, rules)
		if err != nil {
			return nil, fmt.Errorf("%s: %w", r.ID, err)
		}
		if live := s.IntermediateRoot(rules); live != committed {
			return nil, fmt.Errorf("%s: live root %s, committed root %s", r.ID, live, committed)
		}
		logs := []Log{}
		for _, l := range receipt.Logs {
			topics := []string{}
			for _, topic := range l.Topics {
				topics = append(topics, topic.Hex())
			}
			logs = append(logs, Log{strings.ToLower(l.Address.Hex()), topics, hexutil.Encode(l.Data)})
		}
		w.Replies = append(w.Replies, Reply{r.ID, "accepted", hexutil.Encode(result.ReturnData), receipt.GasUsed,
			receipt.Status == types.ReceiptStatusSuccessful, logs, post, receipt.CumulativeGasUsed, committed.Hex()})
	}
	version, err := pinned()
	if err != nil {
		return nil, err
	}
	bloom := types.MergeBloom(receipts)
	w.Summary = Summary{version, "Osaka", len(rows), pool.CumulativeUsed(), limits, limit, before.Hex(),
		w.Replies[len(rows)-1].StateRoot, types.DeriveSha(receipts, trie.NewStackTrie(nil)).Hex(), hexutil.Encode(bloom[:])}
	return w, nil
}

// pinned reports the geth module linked into this binary. A test binary has no module list and reports the pin alone.
func pinned() (string, error) {
	info, ok := debug.ReadBuildInfo()
	if !ok {
		return "", errors.New("no build information")
	}
	for _, m := range info.Deps {
		if m.Path != gethModule {
			continue
		}
		if m.Version != gethVersion || m.Replace != nil {
			return "", fmt.Errorf("linked geth %s, want %s", m.Version, gethVersion)
		}
		return "geth " + m.Version + " " + m.Sum, nil
	}
	return "geth " + gethVersion + " (unverified build)", nil
}

func main() {
	w, err := run(os.Stdin)
	if err != nil {
		fmt.Fprintln(os.Stderr, "oracle:", err)
		os.Exit(1)
	}
	var out bytes.Buffer
	enc := json.NewEncoder(&out)
	for _, r := range w.Replies {
		if err = enc.Encode(r); err != nil {
			break
		}
	}
	if err = errors.Join(err, enc.Encode(w.Summary)); err == nil {
		_, err = os.Stdout.Write(out.Bytes())
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "oracle:", err)
		os.Exit(1)
	}
}
