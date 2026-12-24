package main

import (
	"fmt"
	"math/big"
	"strings"
	"testing"
)

// Expected values are worked by hand from the Osaka gas schedule, never copied from an engine.

const (
	sender = "0x3333333333333333333333333333333333333333"
	target = "0x1111111111111111111111111111111111111111"
	miner  = "0x2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a2a"
	// LOG0 of nothing, SSTORE(0, CALLDATASIZE), then return the 32-byte CALLVALUE.
	contract = "0x5f5fa0365f55345f5260205ff3"
)

func row(id, limit, pre, nonce, value, data string) string {
	return fmt.Sprintf(`{"id":%q,"fork":"Osaka","env":{"currentCoinbase":%q,"currentGasLimit":%q,"currentNumber":"0x01",`+
		`"currentTimestamp":"0x03e8","currentRandom":"0x%064x","currentDifficulty":"0x00","currentBaseFee":"0x07","currentExcessBlobGas":"0x00"},`+
		`"pre":%s,"tx":{"type":0,"sender":%q,"nonce":%q,"gasLimit":"0x0186a0","to":%q,"value":%q,"data":%q,`+
		`"maxFeePerGas":"0x09","maxPriorityFeePerGas":"0x09","accessList":[]}}`+"\n", id, miner, limit, 0, pre, sender, nonce, target, value, data)
}

func alloc(code string) string {
	return fmt.Sprintf(`{%q:{"nonce":"0x00","balance":"0x1e8480","code":"0x","storage":{}},%q:{"nonce":"0x01","balance":"0x00","code":%q,"storage":{}}}`,
		sender, target, code)
}

func want(t *testing.T, name string, got, expected any) {
	t.Helper()
	if fmt.Sprint(got) != fmt.Sprint(expected) {
		t.Errorf("%s: got %v, want %v", name, got, expected)
	}
}

func balance(r Reply, a string) *big.Int {
	v, _ := new(big.Int).SetString(strings.TrimPrefix(r.Post[a].Balance, "0x"), 16)
	return v
}

func TestTransfersShareOneState(t *testing.T) {
	w, err := run(strings.NewReader(row("a", "0x030d40", alloc("0x"), "0x", "0x05", "0x") + row("b", "0x030d40", "{}", "0x01", "0x06", "0x")))
	if err != nil {
		t.Fatal(err)
	}
	for i, r := range w.Replies {
		n := int64(i + 1)
		want(t, "gas", r.GasUsed, 21000)
		want(t, "cumulative", r.CumulativeGasUsed, 21000*n)
		want(t, "success", r.Success, true)
		want(t, "logs", len(r.Logs), 0)
		want(t, "miner", balance(r, miner), 21000*2*n)
	}
	last := w.Replies[1]
	want(t, "sender", balance(last, sender), 2000000-2*21000*9-11)
	want(t, "target", balance(last, target), 11)
	want(t, "nonce", last.Post[sender].Nonce, "0x02")
	want(t, "gas used", w.Summary.GasUsed, 42000)
	want(t, "gas limits", w.Summary.GasLimitSum, 200000)
}

func TestStorageLogAndOutputPersist(t *testing.T) {
	w, err := run(strings.NewReader(row("a", "0x030d40", alloc(contract), "0x", "0x05", "0xff") + row("b", "0x030d40", "{}", "0x01", "0x06", "0xffff")))
	if err != nil {
		t.Fatal(err)
	}
	a, b := w.Replies[0], w.Replies[1]
	// 21000 + 16 calldata + 398 of plain opcodes and LOG0, then a cold zero to non-zero SSTORE at 22100.
	want(t, "first gas", a.GasUsed, 21000+16+398+22100)
	// The slot is non-zero but cold again in the second transaction, so SSTORE is 2100 + 2900.
	want(t, "second gas", b.GasUsed, 21000+32+398+5000)
	want(t, "output", b.Output, fmt.Sprintf("0x%064x", 6))
	want(t, "log count", len(b.Logs), 1)
	want(t, "log address", b.Logs[0].Address, target)
	want(t, "slot after a", a.Post[target].Storage[fmt.Sprintf("0x%064x", 0)], "0x01")
	want(t, "slot after b", b.Post[target].Storage[fmt.Sprintf("0x%064x", 0)], "0x02")
	want(t, "code", b.Post[target].Code, contract)
}

func TestRefusals(t *testing.T) {
	ok := row("a", "0x030d40", alloc("0x"), "0x", "0x05", "0x")
	for name, in := range map[string]string{
		"nonce":           ok + row("b", "0x030d40", "{}", "0x", "0x05", "0x"),
		"block gas limit": row("a", "0x01d4c0", alloc("0x"), "0x", "0x05", "0x") + row("b", "0x01d4c0", "{}", "0x01", "0x05", "0x"),
		"balance":         row("a", "0x030d40", alloc("0x"), "0x", "0x1e8480", "0x"),
		"fee below base":  strings.Replace(ok, `"maxFeePerGas":"0x09","maxPriorityFeePerGas":"0x09"`, `"maxFeePerGas":"0x06","maxPriorityFeePerGas":"0x06"`, 1),
		"second pre":      ok + row("b", "0x030d40", alloc("0x"), "0x01", "0x05", "0x"),
		"changed env":     ok + strings.Replace(row("b", "0x030d40", "{}", "0x01", "0x05", "0x"), `"0x03e8"`, `"0x03e9"`, 1),
		"duplicate id":    ok + row("a", "0x030d40", "{}", "0x01", "0x05", "0x"),
		"unknown field":   strings.Replace(ok, `"fork"`, `"expect":1,"fork"`, 1),
		"missing field":   strings.Replace(ok, `"value":"0x05",`, "", 1),
		"typed":           strings.Replace(ok, `"type":0`, `"type":2`, 1),
		"empty":           "",
		"blockhash":       row("a", "0x030d40", alloc("0x5f4000"), "0x", "0x05", "0x"),
	} {
		if _, err := run(strings.NewReader(in)); err == nil {
			t.Errorf("%s: accepted", name)
		} else {
			t.Logf("%s: %v", name, err)
		}
	}
}
