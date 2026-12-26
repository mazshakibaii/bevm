package main

import (
	"crypto/ecdsa"
	"math/big"

	"github.com/ethereum/go-ethereum/common"
	"github.com/ethereum/go-ethereum/core/types"
	"github.com/ethereum/go-ethereum/crypto"
	"github.com/ethereum/go-ethereum/rlp"
	"github.com/ethereum/go-ethereum/trie"
	"github.com/holiman/uint256"
)

// fault is a block with one thing wrong. `bevm` is the name that EELS and the official tests have for the broken rule.
type fault struct {
	name, bevm, revm string
	raw              []byte
}

// planted has a fault for each part of the work: reading, the header, signatures, transactions, and each comparison at the end.
func planted(valid *types.Block) []fault {
	var out []fault
	same := func(name, rule string, edit func(*types.Header, *types.Body)) {
		out = append(out, fault{name, rule, rule, must(rlp.EncodeToBytes(changed(valid, edit)))})
	}
	header := func(name, rule string, edit func(*types.Header)) {
		same(name, rule, func(h *types.Header, _ *types.Body) { edit(h) })
	}
	other := common.HexToHash("0x01")

	// Results of the block.
	header("gas used", "INVALID_GAS_USED", func(h *types.Header) { h.GasUsed++ })
	header("state root", "INVALID_STATE_ROOT", func(h *types.Header) { h.Root = other })
	header("transactions root", "INVALID_TRANSACTIONS_ROOT", func(h *types.Header) { h.TxHash = other })
	header("receipts root", "INVALID_RECEIPTS_ROOT", func(h *types.Header) { h.ReceiptHash = other })
	header("logs bloom", "INVALID_LOG_BLOOM", func(h *types.Header) { h.Bloom[0] ^= 1 })
	header("withdrawals root", "INVALID_WITHDRAWALS_ROOT", func(h *types.Header) { h.WithdrawalsHash = &other })
	header("blob gas used", "INCORRECT_BLOB_GAS_USED", func(h *types.Header) { used := *h.BlobGasUsed + blob; h.BlobGasUsed = &used })
	header("requests hash", "INVALID_REQUESTS", func(h *types.Header) { h.RequestsHash = &other })

	// The header against its parent.
	header("parent hash", "UNKNOWN_PARENT", func(h *types.Header) { h.ParentHash = other })
	header("base fee", "INVALID_BASEFEE_PER_GAS", func(h *types.Header) { h.BaseFee = big.NewInt(8) })
	header("gas limit", "INVALID_GASLIMIT", func(h *types.Header) { h.GasLimit += gasLimit / 1024 })
	header("gas used above the limit", "INVALID_GAS_USED_ABOVE_LIMIT", func(h *types.Header) { h.GasUsed = h.GasLimit + 1 })
	header("number", "INVALID_BLOCK_NUMBER", func(h *types.Header) { h.Number = big.NewInt(2) })
	header("timestamp", "INVALID_BLOCK_TIMESTAMP_OLDER_THAN_PARENT", func(h *types.Header) { h.Time = parentTime })
	header("excess blob gas", "INCORRECT_EXCESS_BLOB_GAS", func(h *types.Header) { excess := *h.ExcessBlobGas + 1; h.ExcessBlobGas = &excess })
	header("extra data", "EXTRA_DATA_TOO_BIG", func(h *types.Header) { h.Extra = make([]byte, 33) })
	header("difficulty", "IMPORT_IMPOSSIBLE_DIFFICULTY_OVER_PARIS", func(h *types.Header) { h.Difficulty = big.NewInt(1) })
	header("nonce", "IMPORT_IMPOSSIBLE_PARIS_WRONG_POW", func(h *types.Header) { h.Nonce = types.EncodeNonce(1) })
	header("uncles hash", "IMPORT_IMPOSSIBLE_UNCLES_OVER_PARIS", func(h *types.Header) { h.UncleHash = other })
	header("no requests hash", "INCORRECT_BLOCK_FORMAT", func(h *types.Header) { h.RequestsHash = nil })
	same("an uncle", "IMPORT_IMPOSSIBLE_UNCLES_OVER_PARIS", func(_ *types.Header, b *types.Body) { b.Uncles = []*types.Header{valid.Header()} })

	// Transactions and withdrawals, with the right root and blob gas in the header.
	txs := func(name, rule, words string, edit func(types.Transactions) types.Transactions) {
		b := changed(valid, func(h *types.Header, b *types.Body) {
			b.Transactions = edit(b.Transactions)
			var blobs uint64
			for _, tx := range b.Transactions {
				blobs += tx.BlobGas()
			}
			h.BlobGasUsed = &blobs
			h.TxHash = types.DeriveSha(types.Transactions(b.Transactions), trie.NewStackTrie(nil))
		})
		out = append(out, fault{name, rule, words, must(rlp.EncodeToBytes(b))})
	}
	last := func(edit func(*types.DynamicFeeTx, *types.Header) *ecdsa.PrivateKey) func(types.Transactions) types.Transactions {
		return func(all types.Transactions) types.Transactions {
			tx := all[len(all)-1]
			to := *tx.To()
			inner := &types.DynamicFeeTx{ChainID: tx.ChainId(), Nonce: tx.Nonce(), GasTipCap: tx.GasTipCap(), GasFeeCap: tx.GasFeeCap(),
				Gas: tx.Gas(), To: &to, Value: tx.Value(), Data: tx.Data()}
			key := edit(inner, valid.Header())
			if key == nil {
				key = newUser("request sender").key
			}
			all[len(all)-1] = types.MustSignNewTx(key, types.LatestSignerForChainID(inner.ChainID), inner)
			return all
		}
	}
	txs("a high s", "INVALID_SIGNATURE_VRS", "INVALID_SIGNATURE_VRS", func(all types.Transactions) types.Transactions {
		tx := all[len(all)-1]
		v, r, s := tx.RawSignatureValues()
		to := *tx.To()
		all[len(all)-1] = types.NewTx(&types.DynamicFeeTx{ChainID: tx.ChainId(), Nonce: tx.Nonce(), GasTipCap: tx.GasTipCap(), GasFeeCap: tx.GasFeeCap(),
			Gas: tx.Gas(), To: &to, Value: tx.Value(), Data: tx.Data(), V: new(big.Int).Xor(v, big.NewInt(1)), R: r, S: new(big.Int).Sub(crypto.S256().Params().N, s)})
		return all
	})
	txs("a nonce too high", "NONCE_MISMATCH_TOO_HIGH", "nonce", last(func(t *types.DynamicFeeTx, _ *types.Header) *ecdsa.PrivateKey { t.Nonce++; return nil }))
	txs("a sender without ether", "INSUFFICIENT_ACCOUNT_FUNDS", "lack of funds", last(func(t *types.DynamicFeeTx, _ *types.Header) *ecdsa.PrivateKey {
		return newUser("nobody").key
	}))
	txs("another chain", "INVALID_CHAINID", "invalid chain ID", last(func(t *types.DynamicFeeTx, _ *types.Header) *ecdsa.PrivateKey {
		t.ChainID = big.NewInt(2)
		return nil
	}))
	txs("a fee below the base fee", "INSUFFICIENT_MAX_FEE_PER_GAS", "gas price is less than basefee", last(func(t *types.DynamicFeeTx, h *types.Header) *ecdsa.PrivateKey {
		t.GasFeeCap = big.NewInt(6)
		return nil
	}))
	txs("too little gas", "INTRINSIC_GAS_TOO_LOW", "call gas cost", last(func(t *types.DynamicFeeTx, _ *types.Header) *ecdsa.PrivateKey { t.Gas = 21_000; return nil }))
	txs("more gas than a transaction may have", "GAS_LIMIT_EXCEEDS_MAXIMUM", "gas limit", last(func(t *types.DynamicFeeTx, _ *types.Header) *ecdsa.PrivateKey {
		t.Gas = 1<<24 + 1
		return nil
	}))
	txs("more gas than is left in the block", "GAS_ALLOWANCE_EXCEEDED", "gas limit", func(all types.Transactions) types.Transactions {
		// The first creates a contract with an invalid instruction, which burns all of its 2^24. The next can't have as much.
		for i, data := range [][]byte{{0xfe}, nil} {
			all = append(all, types.MustSignNewTx(newUser("blob sender").key, signer, &types.DynamicFeeTx{ChainID: config.ChainID, Nonce: uint64(1 + i),
				GasTipCap: big.NewInt(2), GasFeeCap: big.NewInt(9), Gas: 1 << 24, Value: new(big.Int), Data: data}))
		}
		return all
	})
	txs("too many blobs", "TYPE_3_TX_MAX_BLOB_GAS_ALLOWANCE_EXCEEDED", "TYPE_3_TX_MAX_BLOB_GAS_ALLOWANCE_EXCEEDED", func(all types.Transactions) types.Transactions {
		version := common.Hash{1}
		for i := range 2 {
			all = append(all, types.MustSignNewTx(newUser("blob sender").key, signer, &types.BlobTx{ChainID: uint256.NewInt(1), Nonce: uint64(1 + i),
				GasTipCap: uint256.NewInt(2), GasFeeCap: uint256.NewInt(9), Gas: 21_000, To: miner, Value: new(uint256.Int), BlobFeeCap: uint256.NewInt(9),
				BlobHashes: []common.Hash{version, version, version, version, version}}))
		}
		return all
	})
	txs("one transaction fewer", "INVALID_GAS_USED", "INVALID_GAS_USED", func(all types.Transactions) types.Transactions { return all[:len(all)-1] })
	same("one Gwei more withdrawn", "INVALID_STATE_ROOT", func(h *types.Header, b *types.Body) {
		b.Withdrawals[0].Amount++
		root := types.DeriveSha(types.Withdrawals(b.Withdrawals), trie.NewStackTrie(nil))
		h.WithdrawalsHash = &root
	})

	// Bytes that are no block.
	raw := must(rlp.EncodeToBytes(valid))
	out = append(out, fault{"a byte after the block", "RLP_STRUCTURES_ENCODING", "RLP_STRUCTURES_ENCODING", append(append([]byte{}, raw...), 0)},
		fault{"a missing byte", "RLP_STRUCTURES_ENCODING", "RLP_STRUCTURES_ENCODING", raw[:len(raw)-1]})
	return out
}
