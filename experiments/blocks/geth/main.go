// Writes the block workloads and what pinned Geth makes of them: go run . DIR
//
// For each workload, NAME.json is the input of both programs and NAME.geth.json has Geth's receipts, requests and state. Geth builds
// each block and then imports its bytes into a new chain, so every root and every header field is checked by a client that is not
// under test. faults.json has the block of mixed.json and then the same block with one fault each, which Geth must refuse. All of it is synthetic and deterministic.
package main

import (
	"bytes"
	"crypto/ecdsa"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"math/big"
	"os"
	"path/filepath"
	"strings"

	"github.com/ethereum/go-ethereum/common"
	"github.com/ethereum/go-ethereum/common/hexutil"
	"github.com/ethereum/go-ethereum/consensus/beacon"
	"github.com/ethereum/go-ethereum/consensus/ethash"
	"github.com/ethereum/go-ethereum/core"
	"github.com/ethereum/go-ethereum/core/rawdb"
	"github.com/ethereum/go-ethereum/core/types"
	"github.com/ethereum/go-ethereum/crypto"
	"github.com/ethereum/go-ethereum/params"
	"github.com/ethereum/go-ethereum/rlp"
	"github.com/ethereum/go-ethereum/version"
	"github.com/holiman/uint256"
)

const (
	transactions = 256
	gasLimit     = 30_000_000
	// December 2025.
	parentTime = 1_764_900_000
	deadline   = 1 << 40
	blob       = params.BlobTxBlobGasPerBlob
)

var (
	miner  = common.HexToAddress("0x2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a")
	ether  = big.NewInt(params.Ether)
	config = params.MergedTestChainConfig
	signer = types.LatestSigner(config)
	// The runtime code of the contracts that experiments/workloads times.
	token, pool []byte
)

func must[T any](v T, err error) T {
	if err != nil {
		log.Fatal(err)
	}
	return v
}

func ensure(ok bool, format string, args ...any) {
	if !ok {
		log.Fatalf(format, args...)
	}
}

func hash(label string) common.Hash { return crypto.Keccak256Hash([]byte("bevm block " + label)) }

func address(label string) common.Address { return common.BytesToAddress(hash(label).Bytes()) }

type user struct {
	key *ecdsa.PrivateKey
	at  common.Address
}

func newUser(label string) user {
	key := must(crypto.ToECDSA(hash(label).Bytes()))
	return user{key, crypto.PubkeyToAddress(key.PublicKey)}
}

func times(n int64, unit *big.Int) *big.Int { return new(big.Int).Mul(big.NewInt(n), unit) }

func word(v any) []byte {
	switch v := v.(type) {
	case common.Address:
		return common.LeftPadBytes(v.Bytes(), 32)
	case *big.Int:
		return common.BigToHash(v).Bytes()
	case int:
		return word(big.NewInt(int64(v)))
	}
	panic("word")
}

// mapped is the slot of an entry of a Solidity mapping.
func mapped(slot int, keys ...common.Address) common.Hash {
	at := common.BytesToHash(word(slot))
	for _, k := range keys {
		at = crypto.Keccak256Hash(word(k), at.Bytes())
	}
	return at
}

func call(signature string, args ...any) []byte {
	out := crypto.Keccak256([]byte(signature))[:4]
	for _, a := range args {
		out = append(out, word(a)...)
	}
	return out
}

// market is one pool with its two tokens.
type market struct {
	tokens [2]common.Address
	pool   common.Address
}

func newMarket(label string) market {
	return market{[2]common.Address{address(label + " token0"), address(label + " token1")}, address(label + " pool")}
}

// fund gives the pool its reserves, and each holder an allowance and a balance of both tokens. A saver has a balance of one of them.
func (m market) fund(alloc types.GenesisAlloc, holders, savers []common.Address) {
	reserves := [2]*big.Int{times(1_000_000, ether), times(2_000_000, ether)}
	held := times(10_000, ether)
	for i, t := range m.tokens {
		supply := new(big.Int).Add(reserves[i], times(int64(len(holders)+len(savers)/2), held))
		slots := map[common.Hash]common.Hash{common.BytesToHash(word(0)): common.BigToHash(supply), mapped(1, m.pool): common.BigToHash(reserves[i])}
		for _, h := range holders {
			slots[mapped(1, h)] = common.BigToHash(held)
			slots[mapped(2, h, m.pool)] = common.BigToHash(times(1_000_000, ether))
		}
		for n := i; n < len(savers); n += 2 {
			slots[mapped(1, savers[n])] = common.BigToHash(held)
		}
		alloc[t] = types.Account{Nonce: 1, Balance: new(big.Int), Code: token, Storage: slots}
	}
	packed := new(big.Int).Or(reserves[0], new(big.Int).Lsh(reserves[1], 112))
	packed.Or(packed, new(big.Int).Lsh(big.NewInt(900), 224))
	alloc[m.pool] = types.Account{Nonce: 1, Balance: new(big.Int), Code: pool, Storage: map[common.Hash]common.Hash{
		common.BytesToHash(word(0)): common.BytesToHash(word(m.tokens[0])), common.BytesToHash(word(1)): common.BytesToHash(word(m.tokens[1])),
		common.BytesToHash(word(2)): common.BigToHash(packed), common.BytesToHash(word(3)): common.BytesToHash(word(1)),
	}}
}

// step is what the n-th transaction does: an ether transfer, a token transfer or a swap.
type step struct {
	from user
	to   common.Address
	at   market
}

type workload struct {
	name  string
	steps []step
	alloc types.GenesisAlloc
	// Where the 16 withdrawals go.
	paid []common.Address
}

// mixed is the block of experiments/workloads with signatures: 32 users, one pool and its two tokens. `savers` more accounts, an
// even number, hold ether and one of the tokens, and the block touches none of them.
func mixed(name string, savers int) workload {
	const users = 32
	w := workload{name: name, alloc: types.GenesisAlloc{}}
	all, at := make([]user, users), newMarket("shared")
	var holders, extra []common.Address
	for i := range all {
		all[i] = newUser(fmt.Sprintf("user %d", i))
		holders = append(holders, all[i].at)
	}
	for i := range savers {
		extra = append(extra, address(fmt.Sprintf("saver %d", i)))
		w.alloc[extra[i]] = types.Account{Balance: ether}
	}
	at.fund(w.alloc, holders, extra)
	for n := range transactions {
		from := (n + n/4) % users
		w.steps = append(w.steps, step{all[from], all[(from+1+n%(users-1))%users].at, at})
	}
	w.paid = holders[:16]
	return w
}

// spread has the same 256 steps, but each has a sender and a receiver of its own, and each four of them a pool and tokens of
// their own. The 16 withdrawals go to accounts that do not exist yet.
func spread() workload {
	w := workload{name: "spread", alloc: types.GenesisAlloc{}}
	for g := range transactions / 4 {
		at := newMarket(fmt.Sprintf("market %d", g))
		var holders []common.Address
		for n := range 4 {
			from, to := newUser(fmt.Sprintf("sender %d", 4*g+n)), address(fmt.Sprintf("receiver %d", 4*g+n))
			holders = append(holders, from.at, to)
			w.steps = append(w.steps, step{from, to, at})
		}
		at.fund(w.alloc, holders, nil)
	}
	for i := range 16 {
		w.paid = append(w.paid, address(fmt.Sprintf("validator %d", i)))
	}
	return w
}

// txs are the steps, one blob transaction and one request for a withdrawal, so that the block has blob gas and a request to compare.
func (w workload) txs() types.Transactions {
	var out types.Transactions
	nonces := map[common.Address]uint64{}
	add := func(n int, from user, to common.Address, gas uint64, value *big.Int, data []byte) {
		nonce := nonces[from.at]
		nonces[from.at]++
		// A quarter is legacy with EIP-155. Every price comes to 9 wei.
		if n/4%4 == 3 {
			out = append(out, types.MustSignNewTx(from.key, signer, &types.LegacyTx{Nonce: nonce, GasPrice: big.NewInt(9), Gas: gas, To: &to, Value: value, Data: data}))
			return
		}
		out = append(out, types.MustSignNewTx(from.key, signer, &types.DynamicFeeTx{ChainID: config.ChainID, Nonce: nonce,
			GasTipCap: big.NewInt(2), GasFeeCap: big.NewInt(9), Gas: gas, To: &to, Value: value, Data: data}))
	}
	zero := new(big.Int)
	for n, s := range w.steps {
		switch n % 4 {
		case 1:
			add(n, s.from, s.to, 21_000, big.NewInt(1_000_000_000+int64(n)), nil)
		case 3:
			amount := new(big.Int).Add(times(10, ether), big.NewInt(int64(n)))
			forward := 1 - n/4%2
			add(n, s.from, s.at.pool, 200_000, zero, call("swapExactIn(bool,uint256,uint256,address,uint256)",
				forward, amount, new(big.Int).Div(amount, big.NewInt(4)), s.from.at, deadline))
		default:
			amount := new(big.Int).Add(times(3, ether), big.NewInt(int64(n)))
			add(n, s.from, s.at.tokens[n/2%2], 100_000, zero, call("transfer(address,uint256)", s.to, amount))
		}
	}
	commitment := hash("blob")
	commitment[0] = 1
	carrier := newUser("blob sender")
	out = append(out, types.MustSignNewTx(carrier.key, signer, &types.BlobTx{ChainID: uint256.NewInt(1), GasTipCap: uint256.NewInt(2),
		GasFeeCap: uint256.NewInt(9), Gas: 21_000, To: miner, Value: new(uint256.Int), BlobFeeCap: uint256.NewInt(9), BlobHashes: []common.Hash{commitment}}))
	// EIP-7002: a public key of 48 bytes and an amount of 8.
	request := append(append(hash("validator key").Bytes(), hash("validator key end").Bytes()[:16]...), binary.BigEndian.AppendUint64(nil, 1)...)
	add(0, newUser("request sender"), params.WithdrawalQueueAddress, 200_000, big.NewInt(1), request)
	return out
}

func (w workload) genesis() *core.Genesis {
	for _, s := range w.steps {
		w.alloc[s.from.at] = types.Account{Balance: ether}
		w.alloc[s.to] = types.Account{Balance: ether}
	}
	for _, label := range []string{"blob sender", "request sender"} {
		w.alloc[newUser(label).at] = types.Account{Balance: ether}
	}
	for at, code := range map[common.Address][]byte{params.BeaconRootsAddress: params.BeaconRootsCode, params.HistoryStorageAddress: params.HistoryStorageCode,
		params.WithdrawalQueueAddress: params.WithdrawalQueueCode, params.ConsolidationQueueAddress: params.ConsolidationQueueCode} {
		w.alloc[at] = types.Account{Nonce: 1, Balance: new(big.Int), Code: code}
	}
	// A parent that used half of its gas keeps the base fee, and its blobs give the block an excess to compute.
	excess, used := uint64(10*blob), uint64(8*blob)
	return &core.Genesis{Config: config, Timestamp: parentTime, GasLimit: gasLimit, GasUsed: gasLimit / 2, Difficulty: new(big.Int),
		Mixhash: hash("parent randao"), Coinbase: miner, Alloc: w.alloc, BaseFee: big.NewInt(7), ExcessBlobGas: &excess, BlobGasUsed: &used}
}

func (w workload) build(genesis *core.Genesis) *types.Block {
	_, blocks, _ := core.GenerateChainWithGenesis(genesis, beacon.New(ethash.NewFaker()), 1, func(_ int, b *core.BlockGen) {
		b.SetCoinbase(miner)
		b.SetExtra([]byte("bevm"))
		b.SetParentBeaconRoot(hash("beacon root"))
		for i, to := range w.paid {
			b.AddWithdrawal(&types.Withdrawal{Validator: uint64(1000 + i), Address: to, Amount: uint64(1_000_000 + i)})
		}
		for _, tx := range w.txs() {
			b.AddTx(tx)
		}
	})
	// Nothing in the block reads this, so it can be set at the end.
	return changed(blocks[0], func(h *types.Header, _ *types.Body) { h.MixDigest = hash("randao") })
}

// changed is a copy with other fields. The caller keeps the roots of the body right where they should be.
func changed(b *types.Block, edit func(*types.Header, *types.Body)) *types.Block {
	h := b.Header()
	body := types.Body{Transactions: append(types.Transactions{}, b.Transactions()...), Uncles: append([]*types.Header{}, b.Uncles()...)}
	for _, w := range b.Withdrawals() {
		c := *w
		body.Withdrawals = append(body.Withdrawals, &c)
	}
	edit(h, &body)
	return types.NewBlockWithHeader(h).WithBody(body)
}

type account struct {
	Nonce   string            `json:"nonce"`
	Balance string            `json:"balance"`
	Code    string            `json:"code"`
	Storage map[string]string `json:"storage"`
}

type input struct {
	ID     string             `json:"id"`
	Parent string             `json:"parent"`
	Pre    map[string]account `json:"pre"`
	Blocks []string           `json:"blocks"`
}

type refusal struct {
	Fault string `json:"fault"`
	// What BEVM must answer, and words that the REVM program must use.
	BEVM string `json:"bevm"`
	REVM string `json:"revm"`
	Geth string `json:"geth"`
}

type output struct {
	Geth         string             `json:"geth"`
	Hash         string             `json:"hash"`
	GasUsed      uint64             `json:"gasUsed"`
	StateRoot    string             `json:"stateRoot"`
	ReceiptsRoot string             `json:"receiptsRoot"`
	Receipts     []string           `json:"receipts"`
	Requests     []string           `json:"requests"`
	Post         map[string]account `json:"post"`
	Refused      []refusal          `json:"refused"`
}

func quantity(v *big.Int) string { return hexutil.EncodeBig(v) }

func allocation(alloc types.GenesisAlloc) map[string]account {
	out := map[string]account{}
	for at, a := range alloc {
		slots := map[string]string{}
		for k, v := range a.Storage {
			slots[k.Hex()] = quantity(v.Big())
		}
		out[strings.ToLower(at.Hex())] = account{hexutil.EncodeUint64(a.Nonce), quantity(a.Balance), hexutil.Encode(a.Code), slots}
	}
	return out
}

// load imports the bytes of a block into a new chain, as Geth would after it received them.
func load(genesis *core.Genesis, raw []byte) (*core.BlockChain, *types.Block, error) {
	var b types.Block
	if err := rlp.DecodeBytes(raw, &b); err != nil {
		return nil, nil, err
	}
	options := core.DefaultConfig().WithStateScheme(rawdb.HashScheme)
	options.Preimages = true
	chain := must(core.NewBlockChain(rawdb.NewMemoryDatabase(), genesis, beacon.New(ethash.NewFaker()), options))
	if _, err := chain.InsertChain(types.Blocks{&b}); err != nil {
		chain.Stop()
		return nil, nil, err
	}
	return chain, &b, nil
}

func (w workload) write(dir string, faults func(*types.Block) []fault) {
	genesis := w.genesis()
	block := w.build(genesis)
	raw := must(rlp.EncodeToBytes(block))
	chain, b, err := load(genesis, raw)
	ensure(err == nil, "%s: %v", w.name, err)
	defer chain.Stop()
	ensure(chain.CurrentBlock().Hash() == block.Hash(), "%s is not the head", w.name)

	out := output{Geth: fmt.Sprintf("%d.%d.%d", version.Major, version.Minor, version.Patch), Hash: b.Hash().Hex(), GasUsed: b.GasUsed(), StateRoot: b.Root().Hex(), ReceiptsRoot: b.ReceiptHash().Hex(),
		Post: map[string]account{}, Refused: []refusal{}}
	receipts := chain.GetReceiptsByHash(b.Hash())
	ensure(len(receipts) == len(w.steps)+2, "%s: %d receipts", w.name, len(receipts))
	for i, r := range receipts {
		ensure(r.Status == types.ReceiptStatusSuccessful, "%s: transaction %d failed", w.name, i)
		out.Receipts = append(out.Receipts, hexutil.Encode(must(r.MarshalBinary())))
	}
	dump := must(chain.StateAt(b.Root(), b.Number(), b.Time())).RawDump(nil)
	for at, a := range dump.Accounts {
		ensure(common.IsHexAddress(at), "no preimage of %s", at)
		balance, ok := new(big.Int).SetString(a.Balance, 10)
		ensure(ok, "bad balance of %s", at)
		slots := map[string]string{}
		for k, v := range a.Storage {
			slots[k.Hex()] = quantity(new(big.Int).SetBytes(common.FromHex(v)))
		}
		out.Post[strings.ToLower(at)] = account{hexutil.EncodeUint64(a.Nonce), quantity(balance), hexutil.Encode(a.Code), slots}
	}
	// The queue holds one request, in three slots from its fourth on: its source, and the key with the amount.
	at := params.WithdrawalQueueAddress
	sender := newUser("request sender").at
	data := w.txs()[len(w.steps)+1].Data()
	request := append(append([]byte{1}, sender.Bytes()...), data[:48]...)
	request = binary.LittleEndian.AppendUint64(request, binary.BigEndian.Uint64(data[48:]))
	ensure(types.CalcRequestsHash([][]byte{request}) == *b.RequestsHash(), "%s: %s made another request", w.name, at)
	out.Requests = []string{hexutil.Encode(request)}

	in := input{ID: w.name, Parent: hexutil.Encode(must(rlp.EncodeToBytes(genesis.ToBlock().Header()))), Pre: allocation(genesis.Alloc), Blocks: []string{hexutil.Encode(raw)}}
	var wrong []fault
	if faults != nil {
		wrong = faults(block)
	}
	for _, f := range wrong {
		_, _, err := load(genesis, f.raw)
		ensure(err != nil, "Geth accepts %s", f.name)
		ensure(!bytes.Equal(f.raw, raw), "%s changes nothing", f.name)
		in.Blocks = append(in.Blocks, hexutil.Encode(f.raw))
		out.Refused = append(out.Refused, refusal{f.name, f.bevm, f.revm, strings.SplitN(err.Error(), "\n", 2)[0]})
	}
	save(filepath.Join(dir, w.name+".json"), in)
	save(filepath.Join(dir, w.name+".geth.json"), out)
	fmt.Printf("%s: %d accounts, %d transactions, %d gas, %d bytes, %d faults\n", w.name, len(in.Pre), len(receipts), b.GasUsed(), len(raw), len(out.Refused))
}

func save(path string, v any) {
	text := append(must(json.Marshal(v)), '\n')
	if err := os.WriteFile(path, text, 0o644); err != nil {
		log.Fatal(err)
	}
}

func main() {
	if len(os.Args) != 2 {
		log.Fatal("usage: go run . DIR")
	}
	var artifacts struct {
		Contracts map[string]map[string]any `json:"contracts"`
	}
	text := must(os.ReadFile("../../workloads/fixtures/artifacts.json"))
	if err := json.Unmarshal(text, &artifacts); err != nil {
		log.Fatal(err)
	}
	code := func(name string) []byte {
		s, ok := artifacts.Contracts[name]["bin-runtime"].(string)
		ensure(ok && s != "", "no code of %s", name)
		return common.FromHex(s)
	}
	token, pool = code("Token"), code("Pool")
	if err := os.MkdirAll(os.Args[1], 0o755); err != nil && !errors.Is(err, os.ErrExist) {
		log.Fatal(err)
	}
	mixed("mixed", 0).write(os.Args[1], nil)
	spread().write(os.Args[1], nil)
	mixed("large", 10_000).write(os.Args[1], nil)
	mixed("faults", 0).write(os.Args[1], planted)
}
