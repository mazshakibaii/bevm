// Writes the workload `reads` and what pinned Geth makes of it. run.sh compiles it with ../../blocks/geth, whose helpers it uses.
//
// It is an Amsterdam block of eight transactions. Each one asks for the balance of the same 4,000 accounts, and each of those has 24 KB
// of code. So every transaction reads 98 MB of code that nothing needs. reads.json and reads.geth.json are like the files of the other
// workloads. reads.old.json is the same block for the block test program of `e7f5417` and `59df70e`, which has another protocol, and
// reads.refused.json is the same with a header that says that no gas was used.
package main

import (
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
	"github.com/ethereum/go-ethereum/core/types"
	"github.com/ethereum/go-ethereum/params"
	"github.com/ethereum/go-ethereum/rlp"
	"github.com/ethereum/go-ethereum/version"
)

const (
	readers   = 8
	read      = 4000
	codeSize  = 24_576
	firstRead = 0xabc0000000
	readGas   = 16_700_000
)

// even writes a number in whole bytes, which the old program wants.
func even(v *big.Int) string {
	text := fmt.Sprintf("%x", v)
	return "0x" + strings.Repeat("0", len(text)%2) + text
}

func evenAccounts(alloc types.GenesisAlloc) map[string]account {
	out := map[string]account{}
	for at, a := range alloc {
		ensure(len(a.Storage) == 0, "%s has storage", at)
		out[strings.ToLower(at.Hex())] = account{even(new(big.Int).SetUint64(a.Nonce)), even(a.Balance), hexutil.Encode(a.Code), map[string]string{}}
	}
	return out
}

func main() {
	if len(os.Args) != 2 {
		log.Fatal("usage: go run . DIR")
	}
	dir := os.Args[1]
	amsterdam := *params.MergedTestChainConfig
	amsterdam.AmsterdamTime = new(uint64)
	config, signer = &amsterdam, types.LatestSigner(&amsterdam)

	from, reader := newUser("reader"), common.HexToAddress("0x2121212121212121212121212121212121212121")
	alloc := types.GenesisAlloc{from.at: {Balance: times(1_000_000, ether)}}
	for at, code := range map[common.Address][]byte{params.BeaconRootsAddress: params.BeaconRootsCode, params.HistoryStorageAddress: params.HistoryStorageCode,
		params.WithdrawalQueueAddress: params.WithdrawalQueueCode, params.ConsolidationQueueAddress: params.ConsolidationQueueCode,
		params.BuilderDepositAddress: params.BuilderDepositCode, params.BuilderExitAddress: params.BuilderExitCode} {
		alloc[at] = types.Account{Nonce: 1, Balance: new(big.Int), Code: code}
	}
	big24 := []byte(strings.Repeat("\x5b", codeSize))
	for i := range int64(read) {
		alloc[common.BigToAddress(big.NewInt(firstRead+i))] = types.Account{Nonce: 1, Balance: new(big.Int), Code: big24}
	}
	// i = 4000; do { i -= 1; BALANCE(0xabc0000000 + i) } while (i != 0)
	alloc[reader] = types.Account{Nonce: 1, Balance: new(big.Int), Code: common.FromHex(fmt.Sprintf("61%04x5b600190038064%010x01315080600357"+"00", read, firstRead))}

	limit := uint64(readers * 16_800_000)
	genesis := &core.Genesis{Config: config, Timestamp: parentTime, GasLimit: limit, GasUsed: limit / 2, Difficulty: new(big.Int),
		Mixhash: hash("parent randao"), Coinbase: miner, Alloc: alloc, BaseFee: big.NewInt(7), ExcessBlobGas: new(uint64), BlobGasUsed: new(uint64), SlotNumber: new(uint64)}
	_, blocks, _ := core.GenerateChainWithGenesis(genesis, beacon.New(ethash.NewFaker()), 1, func(_ int, b *core.BlockGen) {
		b.SetCoinbase(miner)
		b.SetParentBeaconRoot(hash("beacon root"))
		for n := range uint64(readers) {
			b.AddTx(types.MustSignNewTx(from.key, signer, &types.LegacyTx{Nonce: n, GasPrice: big.NewInt(7), Gas: readGas, To: &reader, Value: new(big.Int)}))
		}
	})
	block := blocks[0]
	raw := must(rlp.EncodeToBytes(block))
	chain, b, err := load(genesis, raw)
	ensure(err == nil, "reads: %v", err)
	// The block that gave the old figures said that it used no gas.
	refused := must(rlp.EncodeToBytes(changed(block, func(h *types.Header, body *types.Body) {
		h.GasUsed, body.Withdrawals = 0, []*types.Withdrawal{}
	})))
	_, _, wrong := load(genesis, refused)
	ensure(wrong != nil && strings.Contains(wrong.Error(), "invalid gas used"), "reads without gas: %v", wrong)
	defer chain.Stop()
	ensure(chain.CurrentBlock().Hash() == block.Hash(), "reads is not the head")
	ensure(b.Header().BlockAccessListHash != nil && b.Header().SlotNumber != nil, "reads is not an Amsterdam block")
	ensure(types.CalcRequestsHash(nil) == *b.RequestsHash(), "reads makes a request")

	out := output{Geth: fmt.Sprintf("%d.%d.%d", version.Major, version.Minor, version.Patch), Hash: b.Hash().Hex(), GasUsed: b.GasUsed(), StateRoot: b.Root().Hex(),
		ReceiptsRoot: b.ReceiptHash().Hex(), Requests: []string{}, Post: map[string]account{}, Refused: []refusal{}}
	receipts := chain.GetReceiptsByHash(b.Hash())
	ensure(len(receipts) == readers, "reads: %d receipts", len(receipts))
	for i, r := range receipts {
		// 3,000 for each account that a transaction has not touched yet (EIP-8038), so it did reach all of them.
		ensure(r.Status == types.ReceiptStatusSuccessful && r.GasUsed > read*3000, "reads: transaction %d used %d gas", i, r.GasUsed)
		out.Receipts = append(out.Receipts, hexutil.Encode(must(r.MarshalBinary())))
	}
	for at, a := range must(chain.StateAt(b.Root(), b.Number(), b.Time())).RawDump(nil).Accounts {
		ensure(common.IsHexAddress(at), "no preimage of %s", at)
		balance, ok := new(big.Int).SetString(a.Balance, 10)
		ensure(ok, "bad balance of %s", at)
		slots := map[string]string{}
		for k, v := range a.Storage {
			slots[k.Hex()] = quantity(new(big.Int).SetBytes(common.FromHex(v)))
		}
		out.Post[strings.ToLower(at)] = account{hexutil.EncodeUint64(a.Nonce), quantity(balance), hexutil.Encode(a.Code), slots}
	}
	parent, pre := hexutil.Encode(must(rlp.EncodeToBytes(genesis.ToBlock().Header()))), evenAccounts(alloc)
	save(filepath.Join(dir, "reads.json"), input{ID: "reads", Parent: parent, Pre: pre, Blocks: []string{hexutil.Encode(raw)}})
	save(filepath.Join(dir, "reads.geth.json"), out)
	blobs := config.BlobConfig(config.LatestFork(b.Time()))
	for name, raw := range map[string][]byte{"old": raw, "refused": refused} {
		save(filepath.Join(dir, "reads."+name+".json"), map[string]any{"id": "reads", "chainId": 1, "genesis": parent, "pre": pre, "blocks": []any{map[string]any{
			"rlp": hexutil.Encode(raw), "fork": "Amsterdam", "blob": map[string]any{"target": blobs.Target, "max": blobs.Max, "fraction": blobs.UpdateFraction}}}})
	}
	fmt.Printf("reads: %d accounts, %d transactions, %d gas, %d bytes\n", len(pre), len(receipts), b.GasUsed(), len(raw))
}
