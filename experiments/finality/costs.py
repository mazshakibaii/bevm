"""PROTOTYPE cost model in GBP per final trade. DESK ANALYSIS, INCONCLUSIVE. Not a tariff or quote. Only inputs marked S (sourced, see
evidence/S07/sources.json) or T (S01 target) come from evidence. Everything else is INVENTED."""
INPUTS = 30 * (100 * 3600 + 500 * 60)       # T: one steady hour and one 60 s burst a day, 30 days
FINALS = INPUTS * 85 // 100                 # T: 85% new valid
FAILS_PER_FINAL = 10 / 85                   # T: 5% expired + 5% competing. Assume all reach the route.
                                            # The 5% identical retries are answered by the router.
CEILING = 0.05                              # T
PERSON_DAY = 800                            # T: test ceiling
MAINTENANCE_DAYS = 2                        # T: monthly ceiling
USD_PER_GBP = 1.30                          # invented
ETH_USD = 3000                              # invented
GAS_FINAL, GAS_FAILED = 150_000, 50_000     # invented: contract DvP and revert
BATCH_INPUTS = 1000                         # invented: 10 s of steady flow
BATCH_GAS = 650_000                         # invented: verify, commit, execute on the base chain
BYTES_PER_INPUT = 200                       # invented: published data, 1 blob gas per byte (S: EIP-4844)
FAILED_PROOFS = 0.05                        # invented: proof attempts wasted
CANTON_USD_PER_MB = 60                      # S: Global Synchronizer figure in CIP-0129. For a dedicated
                                            # synchronizer this is a sensitivity input only: price unknown
CANTON_MB_PER_TX = 1 / 60                   # S: CIP-0129 "about $1 for a typical transaction"

# Invented monthly operations days, recovery days (one incident or drill) and infrastructure GBP
FIXED = {
    "Fenced writer": (2, 0.5, 600),
    "Existing Ethereum": (2, 1, 400),
    "Validity rollup": (6, 2, 4000),
    "Validium": (8, 3, 5000),
    "Consortium BFT": (8, 2, 2400),
    "Canton/Daml": (6, 2, 3000),
}
# Invented sensitivity: gwei gas, gwei blob gas, USD per proof attempt, Canton price multiplier
SCENARIOS = {"low": (0.1, 0.01, 1, 0.05), "base": (1, 1, 5, 1), "high": (10, 10, 25, 1)}


def cost(route, scenario="base", finals=FINALS):
    if finals <= 0:
        raise ValueError("zero finals fails S01")
    gwei, blob_gwei, proof, multiplier = SCENARIOS[scenario]
    attempts = 1 + FAILS_PER_FINAL
    usd = 0.0
    if route == "Existing Ethereum":
        usd = (GAS_FINAL + GAS_FAILED * FAILS_PER_FINAL) * gwei * 1e-9 * ETH_USD
    elif route in ("Validity rollup", "Validium"):
        batch = BATCH_GAS * gwei * 1e-9 * ETH_USD + proof / (1 - FAILED_PROOFS)
        usd = batch * attempts / BATCH_INPUTS
        if route == "Validity rollup":
            usd += BYTES_PER_INPUT * attempts * blob_gwei * 1e-9 * ETH_USD
    elif route == "Canton/Daml":
        usd = CANTON_USD_PER_MB * CANTON_MB_PER_TX * multiplier * attempts
    ops, recovery, infra = FIXED[route]
    fixed = ((MAINTENANCE_DAYS + ops + recovery) * PERSON_DAY + infra) / finals
    variable = usd / USD_PER_GBP
    return {"fixed": round(fixed, 6), "variable": round(variable, 6), "total": round(fixed + variable, 6),
            "desk_inputs_under_ceiling": fixed + variable <= CEILING}


def thresholds():
    canton = cost("Canton/Daml")
    price = CANTON_USD_PER_MB * (CEILING - canton["fixed"]) / canton["variable"]
    per_final = 1e6 * (CEILING - canton["fixed"]) * USD_PER_GBP / CANTON_USD_PER_MB
    return {"canton_max_usd_per_mb_at_typical_size": round(price, 2),
            "canton_discount_needed": round(1 - price / CANTON_USD_PER_MB, 3),
            "canton_bytes_per_final": round(per_final),     # all submissions behind one final trade
            "canton_bytes_per_submission": round(per_final / (1 + FAILS_PER_FINAL)),
            "ethereum_gas_per_slot_100_inputs_per_s_s01_mix": 12 * (85 * GAS_FINAL + 10 * GAS_FAILED),
            "ethereum_gas_per_slot_100_successes_per_s": 12 * 100 * GAS_FINAL,
            "min_monthly_finals_for_fixed_cost": {
                r: int(((MAINTENANCE_DAYS + o + d) * PERSON_DAY + i) / CEILING) for r, (o, d, i) in FIXED.items()}}
