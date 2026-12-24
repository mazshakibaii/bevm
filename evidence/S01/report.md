# S01 · What constitutes one final fill?

24 December 2026 · [#1](https://github.com/mazshakibaii/bevm/blob/698868ef42bdfddbf37134cc113958392a4d7bce/discovery/S01.md) · base 3da34f8 · Linux x86-64, Python 3.14.7. Estimated 0.05 person-days including checkout, research, Boat setup, failed checks and review and revisions (8 h/day, cap 0.5).

The [worked example](../../parity/BEVM-Handover.md#worked-trade-and-failure-cases) fixes the two conserved totals. [ADR 0001](../../docs/adr/0001-discovery.md) permits one synthetic writer. [Trade](trade.md) defines the balance oracle, proposed ownership and seven outcomes including uncertain finality. [Targets](targets.md) preregisters the workload, fault limits and decision rule. The actual user, workaround, registers, rights, disclosure rules and budgets all require confirmation.

The completeness check below initially failed on missing files, then on case-sensitive wording. It now finds all 14 answers and the required terms. Manual arithmetic gives 100 units and 100,000 pence across both books before and after each row. This checks the specification only. `bash tools/ci/verify.sh` passed 4 repository tests, 10 kit tests and 10,000 toy traces. [The model](../../parity/tools/settlement_model.py) records successful transitions only and lacks durable holds and independent replay.

```sh
python3 - <<'PY'
from pathlib import Path
src = Path('parity/evidence/targets.template.md').read_text()
dst = Path('evidence/S01/targets.md').read_text()
questions = [row.split('|')[1].strip() for row in src.splitlines() if row.startswith('| ') and '?' in row]
assert len(questions) == 14
for question in questions:
    assert any(question in row and row.split('|')[2].strip() for row in dst.splitlines())
trade = Path('evidence/S01/trade.md').read_text()
assert all(x in trade for x in ('100,000', '£10', '100 units', 'available', 'pending', 'parent'))
print('14 answers and trade terms present')
PY
```

Continue with synthetic S02, S06 and S07. Product and the target owners should supply dated confirmation or revised constraints before scoring. QA needs S02 and independent review for G0. Estimate 0.1–0.25 day for reconciliation if inputs arrive within the remaining S01 budget. Otherwise revisit only on a fresh mandate.
