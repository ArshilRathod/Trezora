"""Deterministic Liquidity & Cash-Flow Forecasting Engine (Python Decimal authoritative)."""
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.money import d_to_float, round_money, to_decimal
from app.models.entities import AccountBalance, BankAccount, CashFlow, FXExposure, FXQuote, LegalEntity


def get_entity_opening_balance_usd(db: Session, entity_id: str, as_of_date: Optional[date] = None) -> Decimal:
    accounts = db.query(BankAccount).filter(BankAccount.entity_id == entity_id, BankAccount.is_active == True).all()
    total = Decimal("0.00")
    for acc in accounts:
        q = db.query(AccountBalance).filter(AccountBalance.account_id == acc.id)
        if as_of_date:
            q = q.filter(AccountBalance.as_of_date <= as_of_date)
        latest = q.order_by(AccountBalance.as_of_date.desc()).first()
        if latest:
            total += to_decimal(latest.balance_usd)
    return round_money(total)


def compute_forecast_from_flows(
    opening_balance_usd: Decimal,
    min_reserve_usd: Decimal,
    flows: List[Dict[str, Any]],
    horizon_days: int = 30,
    start_date: Optional[date] = None,
    warning_buffer_usd: Decimal = Decimal("0.00"),
) -> Dict[str, Any]:
    """Pure deterministic forecast calculation. Accepts dicts of cash flows so it can be
    reused by Scenario Lab and Verification Agent without touching DB state.

    Each flow dict expects: day_offset (int), amount_usd (Decimal/float/str), category, description, counterparty.
    """
    opening = round_money(opening_balance_usd)
    min_res = round_money(min_reserve_usd)
    warn_threshold = round_money(min_res + to_decimal(warning_buffer_usd))
    base = start_date or date(2026, 4, 1)

    grouped: Dict[int, List[Dict[str, Any]]] = {}
    for f in flows:
        off = int(f["day_offset"])
        if 0 <= off <= horizon_days:
            grouped.setdefault(off, []).append(f)

    running = opening
    timeline: List[Dict[str, Any]] = []
    min_balance = opening
    min_balance_day = 0
    first_breach_day: Optional[int] = None
    first_breach_shortfall = Decimal("0.00")
    total_inflows = Decimal("0.00")
    total_outflows = Decimal("0.00")

    for d in range(0, horizon_days + 1):
        day_flows = grouped.get(d, [])
        day_in = Decimal("0.00")
        day_out = Decimal("0.00")
        events: List[Dict[str, Any]] = []
        for f in day_flows:
            amt = round_money(f["amount_usd"])
            if amt >= 0:
                day_in += amt
            else:
                day_out += amt  # negative
            events.append(
                {
                    "category": f.get("category", "other"),
                    "description": f.get("description", ""),
                    "amount_usd": d_to_float(amt),
                    "counterparty": f.get("counterparty", ""),
                    "status": f.get("status", "scheduled"),
                }
            )
        opening_day = running
        running = round_money(running + day_in + day_out)
        total_inflows += day_in
        total_outflows += abs(day_out)

        reserve_gap = round_money(running - min_res)
        breached = running < min_res
        warning = (not breached) and (running < warn_threshold)

        if breached and first_breach_day is None:
            first_breach_day = d
            first_breach_shortfall = round_money(min_res - running)

        if running < min_balance:
            min_balance = running
            min_balance_day = d

        timeline.append(
            {
                "day": d,
                "date": (base + timedelta(days=d)).isoformat(),
                "opening_balance_usd": d_to_float(opening_day),
                "inflows_usd": d_to_float(day_in),
                "outflows_usd": d_to_float(abs(day_out)),
                "net_flow_usd": d_to_float(day_in + day_out),
                "closing_balance_usd": d_to_float(running),
                "min_reserve_usd": d_to_float(min_res),
                "reserve_gap_usd": d_to_float(reserve_gap),
                "breached": breached,
                "warning": warning,
                "events": events,
            }
        )

    required_funding = round_money(max(Decimal("0.00"), min_res - min_balance))
    ending_surplus = round_money(max(Decimal("0.00"), running - min_res))

    risk_status = "healthy"
    if required_funding > 0:
        risk_status = "critical" if min_balance < 0 else "warning"
    elif min_balance < warn_threshold:
        risk_status = "watch"

    return {
        "horizon_days": horizon_days,
        "opening_balance_usd": d_to_float(opening),
        "ending_balance_usd": d_to_float(running),
        "min_reserve_usd": d_to_float(min_res),
        "warning_threshold_usd": d_to_float(warn_threshold),
        "total_inflows_usd": d_to_float(total_inflows),
        "total_outflows_usd": d_to_float(total_outflows),
        "min_projected_balance_usd": d_to_float(min_balance),
        "min_balance_day": min_balance_day,
        "first_breach_day": first_breach_day,
        "first_breach_shortfall_usd": d_to_float(first_breach_shortfall),
        "required_funding_usd": d_to_float(required_funding),
        "expected_surplus_usd": d_to_float(ending_surplus),
        "risk_status": risk_status,
        "timeline": timeline,
        "assumptions": {
            "calculation_method": "deterministic_scheduled_cash_flow_rollup",
            "currency": "USD",
            "monetary_precision": "Decimal(2 decimal places, ROUND_HALF_UP)",
            "includes_projected_flows": horizon_days > 30,
        },
    }


def forecast_entity_liquidity(
    db: Session,
    entity: LegalEntity,
    horizon_days: int = 30,
    start_date: Optional[date] = None,
    warning_buffer_usd: Decimal = Decimal("0.00"),
) -> Dict[str, Any]:
    opening = get_entity_opening_balance_usd(db, entity.id, start_date)
    cf_rows = (
        db.query(CashFlow)
        .filter(CashFlow.entity_id == entity.id, CashFlow.day_offset <= horizon_days)
        .order_by(CashFlow.day_offset.asc(), CashFlow.created_at.asc())
        .all()
    )
    flows = [
        {
            "day_offset": cf.day_offset,
            "amount_usd": to_decimal(cf.amount_usd),
            "category": cf.category,
            "description": cf.description,
            "counterparty": cf.counterparty,
            "status": cf.status,
        }
        for cf in cf_rows
    ]
    res = compute_forecast_from_flows(
        opening_balance_usd=opening,
        min_reserve_usd=to_decimal(entity.min_cash_reserve_usd),
        flows=flows,
        horizon_days=horizon_days,
        start_date=start_date or (cf_rows[0].flow_date - timedelta(days=cf_rows[0].day_offset) if cf_rows else date(2026, 4, 1)),
        warning_buffer_usd=warning_buffer_usd,
    )
    res["entity_id"] = entity.id
    res["entity_code"] = entity.code
    res["entity_name"] = entity.name
    res["country_code"] = entity.country_code
    res["functional_currency"] = entity.functional_currency
    res["is_synthetic"] = True
    return res


def compute_global_treasury_summary(db: Session, horizon_days: int = 30) -> Dict[str, Any]:
    entities = db.query(LegalEntity).order_by(LegalEntity.code.asc()).all()
    total_cash = Decimal("0.00")
    total_obligations = Decimal("0.00")
    total_inflows = Decimal("0.00")
    total_funding_req = Decimal("0.00")
    total_surplus = Decimal("0.00")
    currency_totals: Dict[str, Decimal] = {}
    entity_summaries: List[Dict[str, Any]] = []
    countries_set = set()

    for ent in entities:
        countries_set.add(ent.country_code)
        fc = forecast_entity_liquidity(db, ent, horizon_days=horizon_days)
        opening = to_decimal(fc["opening_balance_usd"])
        obligations = to_decimal(fc["total_outflows_usd"])
        inflows = to_decimal(fc["total_inflows_usd"])
        req = to_decimal(fc["required_funding_usd"])
        surp = to_decimal(fc["expected_surplus_usd"])

        total_cash += opening
        total_obligations += obligations
        total_inflows += inflows
        total_funding_req += req
        total_surplus += surp

        # Aggregate currency balances from bank accounts
        accounts = db.query(BankAccount).filter(BankAccount.entity_id == ent.id, BankAccount.is_active == True).all()
        for acc in accounts:
            bal = db.query(AccountBalance).filter(AccountBalance.account_id == acc.id).order_by(AccountBalance.as_of_date.desc()).first()
            if bal:
                currency_totals[acc.currency] = currency_totals.get(acc.currency, Decimal("0.00")) + to_decimal(bal.balance_usd)

        entity_summaries.append(
            {
                "entity_id": ent.id,
                "code": ent.code,
                "name": ent.name,
                "country_code": ent.country_code,
                "currency": ent.functional_currency,
                "cash_usd": d_to_float(opening),
                "obligations_usd": d_to_float(obligations),
                "inflows_usd": d_to_float(inflows),
                "min_reserve_usd": d_to_float(ent.min_cash_reserve_usd),
                "min_projected_balance_usd": fc["min_projected_balance_usd"],
                "first_breach_day": fc["first_breach_day"],
                "required_funding_usd": d_to_float(req),
                "surplus_usd": d_to_float(surp),
                "risk_status": fc["risk_status"],
            }
        )

    # FX total unhedged exposure in USD equivalent
    exposures = db.query(FXExposure).all()
    quotes = {
        (q.base_currency, q.quote_currency): to_decimal(q.rate)
        for q in db.query(FXQuote).all()
    }
    fx_exposure_usd = Decimal("0.00")
    for ex in exposures:
        amt = to_decimal(ex.amount)
        if ex.exposure_currency == "USD":
            usd_val = amt
        else:
            rate = quotes.get((ex.exposure_currency, "USD"), Decimal("1.0"))
            usd_val = round_money(amt * rate)
        fx_exposure_usd += usd_val * (Decimal("1.0") - to_decimal(ex.hedge_ratio))

    group_net_position = round_money(total_cash - total_obligations)

    return {
        "as_of_horizon_days": horizon_days,
        "total_global_cash_usd": d_to_float(total_cash),
        "total_obligations_usd": d_to_float(total_obligations),
        "total_scheduled_inflows_usd": d_to_float(total_inflows),
        "net_liquidity_position_usd": d_to_float(group_net_position),
        "available_surplus_usd": d_to_float(total_surplus),
        "total_funding_required_usd": d_to_float(total_funding_req),
        "fx_net_unhedged_exposure_usd": d_to_float(fx_exposure_usd),
        "legal_entities_count": len(entities),
        "countries_count": len(countries_set),
        "currencies_count": len(currency_totals),
        "entities_at_risk": [e for e in entity_summaries if e["risk_status"] in ("warning", "critical")],
        "cash_by_entity": entity_summaries,
        "cash_by_currency": [
            {"currency": ccy, "balance_usd": d_to_float(val)}
            for ccy, val in sorted(currency_totals.items(), key=lambda x: -x[1])
        ],
        "is_synthetic": True,
        "data_label": "Synthetic Demonstration Data",
    }
