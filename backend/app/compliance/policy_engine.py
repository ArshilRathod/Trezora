"""Independent Policy & Compliance Intelligence Engine.

Checks proposed funding plans and treasury metrics against synthetic INTERNAL corporate
treasury policies retrieved from the database. Clearly distinguishes internal company
policy from external regulations (never fabricates RBI/IFSCA/GIFT IFSC citations).
"""
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.money import d_to_float, round_money, to_decimal
from app.models.entities import FXExposure, FXQuote, TreasuryPolicy


def evaluate_funding_plan_compliance(
    db: Session,
    required_funding_usd: Decimal | float | str,
    allocations: List[Dict[str, Any]],
    entity_min_reserve_usd: Decimal | float | str,
    post_funding_min_balance_usd: Decimal | float | str,
    external_borrowing_limit_usd: Optional[Decimal | float | str] = None,
) -> Dict[str, Any]:
    policies = db.query(TreasuryPolicy).order_by(TreasuryPolicy.code.asc()).all()
    checks: List[Dict[str, Any]] = []
    overall_pass = True
    highest_approval_level = "treasury_manager"

    req = round_money(required_funding_usd)
    min_res = round_money(entity_min_reserve_usd)
    post_min = round_money(post_funding_min_balance_usd)
    ext_cap = round_money(external_borrowing_limit_usd) if external_borrowing_limit_usd is not None else Decimal("5000000.00")

    for pol in policies:
        key = pol.rule_key
        threshold = to_decimal(pol.threshold_value) if pol.threshold_value is not None else Decimal("0")

        if key == "max_intercompany_per_lender_usd":
            violators = [
                a for a in allocations
                if a.get("source_type") == "intercompany" and round_money(a.get("allocated_amount_usd", 0)) > threshold
            ]
            passed = len(violators) == 0
            detail = (
                f"All intercompany allocations are within the USD {d_to_float(threshold):,.2f} single-lender limit."
                if passed
                else f"Exceeded limit on: {', '.join(v['source_name'] for v in violators)}."
            )
            checks.append({
                "policy_code": pol.code,
                "policy_name": pol.name,
                "category": pol.category,
                "rule": f"Single-lender intercompany principal ≤ USD {d_to_float(threshold):,.2f}",
                "status": "PASS" if passed else "FAIL",
                "explanation": detail,
                "evidence": pol.summary,
                "required_approval_level": pol.approval_level,
                "is_internal_policy": True,
            })
            if not passed:
                overall_pass = False

        elif key == "enforce_min_cash_reserve":
            passed = post_min >= min_res
            detail = (
                f"Post-funding minimum projected balance (USD {d_to_float(post_min):,.2f}) satisfies minimum reserve (USD {d_to_float(min_res):,.2f})."
                if passed
                else f"Post-funding minimum balance (USD {d_to_float(post_min):,.2f}) remains below reserve (USD {d_to_float(min_res):,.2f})."
            )
            checks.append({
                "policy_code": pol.code,
                "policy_name": pol.name,
                "category": pol.category,
                "rule": f"Post-funding projected cash ≥ minimum reserve (USD {d_to_float(min_res):,.2f})",
                "status": "PASS" if passed else "FAIL",
                "explanation": detail,
                "evidence": pol.summary,
                "required_approval_level": pol.approval_level,
                "is_internal_policy": True,
            })
            if not passed:
                overall_pass = False

        elif key == "prefer_internal_over_external":
            ext_used = sum((round_money(a.get("allocated_amount_usd", 0)) for a in allocations if a.get("source_type") == "external_bank"), Decimal("0"))
            unused_ic = [
                a for a in allocations
                if a.get("source_type") == "intercompany" and round_money(a.get("allocated_amount_usd", 0)) < round_money(a.get("max_available_usd", 0))
            ]
            passed = not (ext_used > 0 and len(unused_ic) > 0)
            detail = (
                "Funding waterfall respected: lower-cost intercompany pools utilized before external borrowing."
                if passed
                else f"External bank used (USD {d_to_float(ext_used):,.2f}) while intercompany capacity remains unused."
            )
            checks.append({
                "policy_code": pol.code,
                "policy_name": pol.name,
                "category": pol.category,
                "rule": "Exhaust lower-cost eligible internal pools before drawing external debt",
                "status": "PASS" if passed else "WARN",
                "explanation": detail,
                "evidence": pol.summary,
                "required_approval_level": pol.approval_level,
                "is_internal_policy": True,
            })

        elif key == "approval_threshold_usd":
            needs_approver = req > threshold
            if needs_approver:
                highest_approval_level = "approver"
            checks.append({
                "policy_code": pol.code,
                "policy_name": pol.name,
                "category": pol.category,
                "rule": f"Plans > USD {d_to_float(threshold):,.2f} require authorized Approver sign-off",
                "status": "REVIEW_REQUIRED" if needs_approver else "PASS",
                "explanation": (
                    f"Funding plan (USD {d_to_float(req):,.2f}) exceeds USD {d_to_float(threshold):,.2f}; formal Approver review is mandatory prior to execution."
                    if needs_approver
                    else f"Funding plan (USD {d_to_float(req):,.2f}) is within Treasury Manager threshold."
                ),
                "evidence": pol.summary,
                "required_approval_level": "approver" if needs_approver else "treasury_manager",
                "is_internal_policy": True,
            })

        elif key == "max_external_bank_facility_usd":
            ext_used = sum((round_money(a.get("allocated_amount_usd", 0)) for a in allocations if a.get("source_type") == "external_bank"), Decimal("0"))
            limit = min(threshold, ext_cap)
            passed = ext_used <= limit
            checks.append({
                "policy_code": pol.code,
                "policy_name": pol.name,
                "category": pol.category,
                "rule": f"External bank draw ≤ USD {d_to_float(limit):,.2f}",
                "status": "PASS" if passed else "FAIL",
                "explanation": (
                    f"External borrowing (USD {d_to_float(ext_used):,.2f}) is within the USD {d_to_float(limit):,.2f} facility cap."
                    if passed
                    else f"External borrowing (USD {d_to_float(ext_used):,.2f}) exceeds USD {d_to_float(limit):,.2f}."
                ),
                "evidence": pol.summary,
                "required_approval_level": pol.approval_level,
                "is_internal_policy": True,
            })
            if not passed:
                overall_pass = False

        elif key == "max_unhedged_fx_exposure_usd":
            exposures = db.query(FXExposure).all()
            quotes = {(q.base_currency, q.quote_currency): to_decimal(q.rate) for q in db.query(FXQuote).all()}
            max_unhedged = Decimal("0.00")
            max_label = "None"
            breaches = []
            for ex in exposures:
                amt = to_decimal(ex.amount)
                usd_eq = amt if ex.exposure_currency == "USD" else round_money(amt * quotes.get((ex.exposure_currency, "USD"), Decimal("1.0")))
                unhedged = round_money(usd_eq * (Decimal("1.0") - to_decimal(ex.hedge_ratio)))
                if unhedged > max_unhedged:
                    max_unhedged = unhedged
                    max_label = f"{ex.exposure_currency}/{ex.reporting_currency} ({ex.exposure_name})"
                if unhedged > threshold:
                    breaches.append(f"{ex.exposure_name} (USD {d_to_float(unhedged):,.0f})")
            passed = len(breaches) == 0
            checks.append({
                "policy_code": pol.code,
                "policy_name": pol.name,
                "category": pol.category,
                "rule": f"Unhedged single-currency FX exposure review above USD {d_to_float(threshold):,.2f}",
                "status": "PASS" if passed else "WARN",
                "explanation": (
                    f"Largest unhedged FX exposure is {max_label} at USD {d_to_float(max_unhedged):,.2f}, within the USD {d_to_float(threshold):,.2f} threshold."
                    if passed
                    else f"Threshold exceeded on: {', '.join(breaches)}. Stress testing and risk review required."
                ),
                "evidence": pol.summary,
                "required_approval_level": pol.approval_level,
                "is_internal_policy": True,
            })

    return {
        "overall_status": "fail" if not overall_pass else ("review_required" if highest_approval_level == "approver" else "pass"),
        "all_hard_rules_passed": overall_pass,
        "required_approval_level": highest_approval_level,
        "checks": checks,
        "disclaimer": "Compliance checks evaluate synthetic INTERNAL corporate treasury policies only. This prototype is NOT certified against RBI, IFSCA, GIFT IFSC, or external legal regulations.",
    }


def search_internal_policies(db: Session, query: str, limit: int = 4) -> List[Dict[str, Any]]:
    """Lightweight keyword-scored retrieval over synthetic internal corporate policy docs."""
    policies = db.query(TreasuryPolicy).all()
    tokens = {t.lower() for t in query.replace(",", " ").replace(".", " ").split() if len(t) > 2}
    scored = []
    for p in policies:
        haystack = f"{p.code} {p.name} {p.category} {p.summary} {p.policy_text}".lower()
        score = sum(1 for tok in tokens if tok in haystack)
        if score > 0 or not tokens:
            scored.append((score, p))
    scored.sort(key=lambda x: (-x[0], x[1].code))
    return [
        {
            "code": p.code,
            "name": p.name,
            "category": p.category,
            "summary": p.summary,
            "policy_text": p.policy_text,
            "approval_level": p.approval_level,
            "version": p.version,
            "is_internal_policy": True,
            "is_synthetic": True,
            "match_score": s,
        }
        for s, p in scored[:limit]
    ]
