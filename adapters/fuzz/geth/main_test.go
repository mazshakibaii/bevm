package main

import (
	"encoding/json"
	"errors"
	"math/big"
	"testing"

	"github.com/ethereum/go-ethereum/common"
	"github.com/ethereum/go-ethereum/common/hexutil"
	"github.com/ethereum/go-ethereum/core/types"
	"github.com/ethereum/go-ethereum/crypto"
)

// The address of the private key 1.
const sender = "0x7e5f4552091a69125d5dfcb7b8c2659029395bdf"

// line is a legacy transaction at a gas price of 10 to a contract, in a block with a base fee of 7. The coinbase is 0x99...99.
func line(t *testing.T, fork, code string, nonce uint64) []byte {
	key, _ := crypto.HexToECDSA("0000000000000000000000000000000000000000000000000000000000000001")
	to := common.HexToAddress("0xc1")
	tx := types.MustSignNewTx(key, types.HomesteadSigner{}, &types.LegacyTx{Nonce: nonce, GasPrice: big.NewInt(10), Gas: 100_000, To: &to, Value: big.NewInt(5)})
	raw, err := tx.MarshalBinary()
	if err != nil {
		t.Fatal(err)
	}
	env := map[string]string{"currentCoinbase": "0x9999999999999999999999999999999999999999", "currentGasLimit": "0x01000000", "currentNumber": "0x05",
		"currentTimestamp": "0x03e8", "currentDifficulty": "0x00"}
	if fork != "Berlin" {
		env["currentBaseFee"], env["currentRandom"], env["currentExcessBlobGas"] = "0x07", common.Hash{}.Hex(), "0x00"
	}
	out, _ := json.Marshal(map[string]any{"id": "a", "fork": fork, "env": env, "txbytes": hexutil.Encode(raw), "pre": map[string]Account{
		sender: {"0x00", "0x1e8480", "0x", map[string]string{}},
		"0x00000000000000000000000000000000000000c1": {"0x01", "0x00", code, map[string]string{"0x01": "0x02"}}}})
	return out
}

// PUSH1 7, PUSH1 1, SSTORE changes slot 1 from 2 to 7: 3 + 3 + 2100 + 2900 on top of 21000. The sender starts with 2,000,000,
// sends 5 and pays 10 for each gas. The coinbase gets 3 of each 10 after London, and all of it before.
func TestAcceptedTransaction(t *testing.T) {
	for fork, tip := range map[string]int64{"Berlin": 10, "Osaka": 3} {
		got, err := execute(line(t, fork, "0x6007600155", 0))
		if err != nil {
			t.Fatal(fork, err)
		}
		const used = 21000 + 3 + 3 + 2100 + 2900
		post := got.Post
		if !got.Success || got.GasUsed != used || len(post) != 3 {
			t.Fatalf("%s: %+v", fork, got)
		}
		for at, want := range map[string]Account{
			sender: {"0x01", quantity(big.NewInt(2_000_000 - 5 - 10*used)), "0x", nil},
			"0x00000000000000000000000000000000000000c1": {"0x01", "0x05", "0x6007600155", nil},
			"0x9999999999999999999999999999999999999999": {"0x00", quantity(big.NewInt(tip * used)), "0x", nil}} {
			if have := post[at]; have.Nonce != want.Nonce || have.Balance != want.Balance || have.Code != want.Code {
				t.Errorf("%s: %s is %+v, not %+v", fork, at, have, want)
			}
		}
		slots := post["0x00000000000000000000000000000000000000c1"].Storage
		if len(slots) != 1 || slots["0x0000000000000000000000000000000000000000000000000000000000000001"] != "0x07" {
			t.Errorf("%s: slots %v", fork, slots)
		}
	}
}

func TestOnlyARevertGivesOutput(t *testing.T) {
	// MSTORE8 of 0xab at 0, then REVERT of that byte. Then the same with INVALID, which takes all the gas.
	for code, want := range map[string]string{"0x60ab60005360016000fd": "0xab", "0x60ab600053fe": "0x"} {
		got, err := execute(line(t, "Osaka", code, 0))
		if err != nil || got.Success || got.Output.String() != want {
			t.Errorf("%s: %+v, %v", code, got, err)
		}
	}
}

// BLOCKHASH of block 4 and a fork without a name are limits of the input. A wrong nonce is a refusal. A missing base fee is a fault.
func TestStops(t *testing.T) {
	missing := map[string]any{}
	json.Unmarshal(line(t, "Osaka", "0x", 0), &missing)
	delete(missing["env"].(map[string]any), "currentBaseFee")
	broken, _ := json.Marshal(missing)
	for _, x := range []struct {
		line           []byte
		status, reason string
	}{{line(t, "Osaka", "0x600440", 0), "unsupported", "BLOCKHASH of a block that is not in the input"},
		{line(t, "Bogota", "0x", 0), "unsupported", "fork Bogota"},
		{line(t, "Osaka", "0x", 1), "invalid", "NONCE_MISMATCH_TOO_HIGH"},
		{broken, "", "currentBaseFee: wrong for Osaka"}} {
		_, err := execute(x.line)
		var stop Stop
		errors.As(err, &stop)
		if err == nil || stop.Status != x.status || err.Error() != x.reason {
			t.Errorf("want %s %s, got %v %v", x.status, x.reason, stop.Status, err)
		}
	}
}
