"""Independent Verification Service (used by Verification Agent and Optimization API).

Independently recalculates funding costs, allocation sums, source capacities,
and minimum reserve restoration using Decimal arithmetic. Rejects inconsistent outputs.
"""
from decimal import Decimal
from typing import Any, Dict, List
from app.core.money import d_to_float, round_money, to_decimal
from app.financial_engine.funding_cost import calculate_source_funding_cost


def verify_funding_plan(
    required_amount_usd: Decimal | float | str,
    allocations: List[Dict[str, Any]],
    reported_total_cost_usd: Decimal | float | str,
    duration_days: int,
    min_projected_balance_before_funding_usd: Decimal | float | str,
    min_reserve_usd: Decimal | float | str,
    source_limits_by_code: Dict[str, Decimal],
) -> Dict[str, Any]:
    required = round_money(required_amount_usd)
    reported_cost = round_money(reported_total_cost_usd)
    pre_min = round_money(min_projected_balance_before_funding_usd)
    reserve = round_money(min_reserve_usd)

    issues: List[str] = []
    checks: List[Dict[str, Any]] = []

    # Check 1: Total allocation equals required funding
    alloc_sum = sum((round_money(a.get("allocated_amount_usd", 0)) for a in allocations), Decimal("0.00"))
    sum_ok = abs(alloc_sum - required) <= Decimal("0.01")
    checks.append({
        "check": "allocation_sum_matches_requirement",
        "passed": sum_ok,
        "expected": d_to_float(required),
        "actual": d_to_float(alloc_sum),
    })
    if not sum_ok:
        issues.append(f"Allocation sum (USD {d_to_float(alloc_sum):,.2f}) does not match required funding (USD {d_to_float(required):,.2f}).")

    # Check 2: Capacity constraints per source
    cap_violations = []
    for a in allocations:
        code = a.get("source_code", "")
        amt = round_money(a.get("allocated_amount_usd", 0))
        if amt < 0:
            cap_violations.append(f"{code} has negative allocation USD {d_to_float(amt):,.2f}")
        if code in source_limits_by_code and amt > round_money(source_limits_by_code[code]) + Decimal("0.01"):
            cap_violations.append(f"{code} allocation USD {d_to_float(amt):,.2f} exceeds limit USD {d_to_float(source_limits_by_code[code]):,.2f}")
    cap_ok = len(cap_violations) == 0
    checks.append({
        "check": "source_capacity_limits",
        "passed": cap_ok,
        "violations": cap_violations,
    })
    if not cap_ok:
        issues.extend(cap_violations)

    # Check 3: Independent Decimal cost recalculation
    recalc_total = Decimal("0.00")
    per_source_diffs = []
    for a in allocations:
        c = calculate_source_funding_cost(
            principal_usd=a.get("allocated_amount_usd", 0),
            annual_interest_rate=a.get("annual_interest_rate", 0),
            duration_days=duration_days,
            variable_fee_rate=a.get("variable_fee_rate", 0),
            fixed_fee_usd=a.get("fixed_fee_usd", 0),
        )
        recalc_total += c["total_cost_usd"]
        reported_line = round_money(a.get("total_cost_usd", 0))
        if abs(reported_line - c["total_cost_usd"]) > Decimal("0.02"):
            per_source_diffs.append(f"{a.get('source_code')}: reported {d_to_float(reported_line)} vs recalculated {d_to_float(c['total_cost_usd'])}")

    cost_ok = abs(recalc_total - reported_cost) <= Decimal("0.05") and len(per_source_diffs) == 0
    checks.append({
        "check": "independent_cost_recalculation",
        "passed": cost_ok,
        "recalculated_total_cost_usd": d_to_float(recalc_total),
        "reported_total_cost_usd": d_to_float(reported_cost),
        "line_mismatches": per_source_diffs,
    })
    if not cost_ok:
        issues.append(f"Cost verification mismatch: reported USD {d_to_float(reported_cost):,.2f} vs independently calculated USD {d_to_float(recalc_total):,.2f}.")

    # Check 4: Post-funding minimum balance restores reserve
    post_min = round_money(pre_min + alloc_sum)
    reserve_ok = post_min >= reserve - Decimal("0.01")
    checks.append({
        "check": "minimum_reserve_restored",
        "passed": reserve_ok,
        "post_funding_min_balance_usd": d_to_float(post_min),
        "min_reserve_usd": d_to_float(reserve),
    })
    if not reserve_ok:
        issues.append(f"Post-funding balance (USD {d_to_float(post_min):,.2f}) fails to restore minimum reserve (USD {d_to_float(reserve):,.2f}).")

    passed = len(issues) == 0
    return {
        "verified": passed,
        "status": "verified" if passed else "rejected",
        "recalculated_total_cost_usd": d_to_float(recalc_total),
        "post_funding_min_balance_usd": d_to_float(post_min),
        "checks": checks,
        "issues": issues,
        "summary": (
            f"Independent verification PASSED all {len(checks)} checks. Recalculated cost USD {d_to_float(recalc_total):,.2f} matches plan; post-funding balance USD {d_to_float(post_min):,.2f} restores minimum reserve."
            if passed
            else f"Independent verification REJECTED plan with {len(issues)} issue(s): " + "; ".join(issues)
        ),
    }
