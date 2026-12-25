"""Real deterministic backend tools invoked by TREZORA AI agents.

Every tool operates directly on the SQLAlchemy database and authoritative Python
financial engine. Every invocation is logged with real input, output, duration, and status.
"""
from decimal import Decimal
import time
from typing import Any, Callable, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.compliance.policy_engine import evaluate_funding_plan_compliance, search_internal_policies
from app.core.money import d_to_float, round_money, to_decimal
from app.financial_engine.fx import calculate_fx_stress
from app.financial_engine.liquidity import compute_global_treasury_summary, forecast_entity_liquidity
from app.financial_engine.verification import verify_funding_plan
from app.models.entities import (
    AgentToolLog,
    CashFlow,
    FXExposure,
    FXQuote,
    FundingSource,
    LegalEntity,
    Transaction,
)
from app.optimization.optimizer import optimize_funding


def execute_logged_tool(
    db: Session,
    investigation_id: str,
    agent_run_id: str,
    tool_name: str,
    tool_input: Dict[str, Any],
    fn: Callable[[], Dict[str, Any]],
) -> Tuple[Dict[str, Any], AgentToolLog]:
    start = time.perf_counter()
    error_msg: Optional[str] = None
    status = "success"
    try:
        output = fn()
    except Exception as exc:
        status = "error"
        error_msg = f"{type(exc).__name__}: {exc}"
        output = {"error": error_msg}
    duration_ms = max(1, int((time.perf_counter() - start) * 1000))

    # Truncate oversized timeline arrays only for log readability while keeping key figures
    logged_output = output
    if isinstance(output, dict) and "timeline" in output and isinstance(output["timeline"], list) and len(output["timeline"]) > 15:
        logged_output = {
            **{k: v for k, v in output.items() if k != "timeline"},
            "timeline_preview_days": output["timeline"][:10],
            "timeline_total_days": len(output["timeline"]),
        }

    log = AgentToolLog(
        investigation_id=investigation_id,
        agent_run_id=agent_run_id,
        tool_name=tool_name,
        tool_input=tool_input,
        tool_output=logged_output,
        status=status,
        error_message=error_msg,
        duration_ms=duration_ms,
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return output, log


def tool_get_cash_flow_records(db: Session, entity_code: str, horizon_days: int = 30) -> Dict[str, Any]:
    entity = db.query(LegalEntity).filter_by(code=entity_code.upper()).first()
    if not entity:
        raise ValueError(f"Legal entity '{entity_code}' not found.")
    flows = (
        db.query(CashFlow)
        .filter(CashFlow.entity_id == entity.id, CashFlow.day_offset <= horizon_days)
        .order_by(CashFlow.day_offset.asc())
        .all()
    )
    recent_txns = (
        db.query(Transaction)
        .filter(Transaction.entity_id == entity.id)
        .order_by(Transaction.txn_date.desc())
        .limit(12)
        .all()
    )
    major_outflows = [
        {
            "day": f.day_offset,
            "date": f.flow_date.isoformat(),
            "category": f.category,
            "description": f.description,
            "amount_usd": d_to_float(f.amount_usd),
            "counterparty": f.counterparty,
        }
        for f in flows
        if to_decimal(f.amount_usd) < 0
    ]
    major_inflows = [
        {
            "day": f.day_offset,
            "date": f.flow_date.isoformat(),
            "category": f.category,
            "description": f.description,
            "amount_usd": d_to_float(f.amount_usd),
            "counterparty": f.counterparty,
        }
        for f in flows
        if to_decimal(f.amount_usd) > 0
    ]
    return {
        "entity_code": entity.code,
        "entity_name": entity.name,
        "horizon_days": horizon_days,
        "scheduled_flows_count": len(flows),
        "historical_sample_count": len(recent_txns),
        "major_outflows": major_outflows,
        "major_inflows": major_inflows,
        "total_scheduled_outflows_usd": d_to_float(sum(abs(to_decimal(f.amount_usd)) for f in flows if to_decimal(f.amount_usd) < 0)),
        "total_scheduled_inflows_usd": d_to_float(sum(to_decimal(f.amount_usd) for f in flows if to_decimal(f.amount_usd) > 0)),
    }


def tool_evaluate_liquidity(db: Session, entity_code: str, horizon_days: int = 30) -> Dict[str, Any]:
    entity = db.query(LegalEntity).filter_by(code=entity_code.upper()).first()
    if not entity:
        raise ValueError(f"Legal entity '{entity_code}' not found.")
    entity_fc = forecast_entity_liquidity(db, entity, horizon_days=horizon_days)
    global_summary = compute_global_treasury_summary(db, horizon_days=horizon_days)
    surplus_entities = [
        {
            "code": e["code"],
            "name": e["name"],
            "cash_usd": e["cash_usd"],
            "surplus_usd": e["surplus_usd"],
        }
        for e in global_summary["cash_by_entity"]
        if e["code"] != entity.code and e["surplus_usd"] > 0
    ]
    return {
        "entity_forecast": entity_fc,
        "group_global_cash_usd": global_summary["total_global_cash_usd"],
        "group_total_obligations_usd": global_summary["total_obligations_usd"],
        "group_net_position_usd": global_summary["net_liquidity_position_usd"],
        "surplus_entities": sorted(surplus_entities, key=lambda x: -x["surplus_usd"]),
    }


def tool_fx_stress_test(
    db: Session,
    base_currency: str = "USD",
    quote_currency: str = "SGD",
    amount: Optional[float] = None,
    stress_rate: Optional[float] = None,
) -> Dict[str, Any]:
    quote = db.query(FXQuote).filter_by(base_currency=base_currency.upper(), quote_currency=quote_currency.upper()).first()
    if not quote:
        raise ValueError(f"No synthetic FX quote found for {base_currency}/{quote_currency}.")
    base_rate = to_decimal(quote.rate)
    if amount is None:
        exp = db.query(FXExposure).filter_by(exposure_currency=base_currency.upper(), reporting_currency=quote_currency.upper()).first()
        amount_dec = to_decimal(exp.amount) if exp else Decimal("3500000.00")
    else:
        amount_dec = round_money(amount)
    s_rate = to_decimal(stress_rate) if stress_rate is not None else round_money(base_rate * Decimal("1.0815"))
    return calculate_fx_stress(
        amount=amount_dec,
        base_currency=base_currency,
        quote_currency=quote_currency,
        base_rate=base_rate,
        stress_rate=s_rate,
    )


def tool_list_funding_sources(
    db: Session,
    custom_source_limits: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    rows = db.query(FundingSource).filter(FundingSource.is_active == True).order_by(FundingSource.priority_rank.asc()).all()
    sources = []
    for r in rows:
        cap = to_decimal(r.max_available_usd)
        override = False
        if custom_source_limits and r.code in custom_source_limits:
            cap = round_money(custom_source_limits[r.code])
            override = True
        sources.append(
            {
                "id": r.id,
                "code": r.code,
                "name": r.name,
                "source_type": r.source_type,
                "currency": r.currency,
                "max_available_usd": d_to_float(cap),
                "annual_interest_rate": float(to_decimal(r.annual_interest_rate)),
                "variable_fee_rate": float(to_decimal(r.variable_fee_rate)),
                "fixed_fee_usd": d_to_float(r.fixed_fee_usd),
                "max_duration_days": r.max_duration_days,
                "policy_notes": r.policy_notes,
                "limit_overridden": override,
                "is_active": r.is_active,
            }
        )
    return {"sources": sources, "count": len(sources)}


def tool_run_funding_optimizer(
    db: Session,
    required_amount_usd: float,
    duration_days: int = 30,
    entity_code: str = "US",
    custom_source_limits: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    entity = db.query(LegalEntity).filter_by(code=entity_code.upper()).first()
    src_data = tool_list_funding_sources(db, custom_source_limits=custom_source_limits)["sources"]
    result = optimize_funding(
        required_amount_usd=required_amount_usd,
        sources=src_data,
        duration_days=duration_days,
        entity_borrowing_limit_usd=to_decimal(entity.borrowing_limit_usd) if entity else None,
    )
    return result


def tool_check_compliance(
    db: Session,
    required_amount_usd: float,
    allocations: List[Dict[str, Any]],
    entity_code: str,
    min_projected_balance_before_usd: float,
) -> Dict[str, Any]:
    entity = db.query(LegalEntity).filter_by(code=entity_code.upper()).first()
    if not entity:
        raise ValueError(f"Legal entity '{entity_code}' not found.")
    alloc_sum = sum(round_money(a.get("allocated_amount_usd", 0)) for a in allocations)
    post_min = round_money(min_projected_balance_before_usd) + alloc_sum
    res = evaluate_funding_plan_compliance(
        db=db,
        required_funding_usd=required_amount_usd,
        allocations=allocations,
        entity_min_reserve_usd=to_decimal(entity.min_cash_reserve_usd),
        post_funding_min_balance_usd=post_min,
        external_borrowing_limit_usd=to_decimal(entity.borrowing_limit_usd),
    )
    res["policy_evidence_docs"] = search_internal_policies(db, "intercompany lending reserve approval borrowing", limit=4)
    return res


def tool_verify_plan(
    db: Session,
    required_amount_usd: float,
    allocations: List[Dict[str, Any]],
    reported_total_cost_usd: float,
    duration_days: int,
    min_projected_balance_before_usd: float,
    entity_code: str,
    custom_source_limits: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    entity = db.query(LegalEntity).filter_by(code=entity_code.upper()).first()
    if not entity:
        raise ValueError(f"Legal entity '{entity_code}' not found.")
    src_data = tool_list_funding_sources(db, custom_source_limits=custom_source_limits)["sources"]
    limits_map = {s["code"]: round_money(s["max_available_usd"]) for s in src_data}
    return verify_funding_plan(
        required_amount_usd=required_amount_usd,
        allocations=allocations,
        reported_total_cost_usd=reported_total_cost_usd,
        duration_days=duration_days,
        min_projected_balance_before_funding_usd=min_projected_balance_before_usd,
        min_reserve_usd=to_decimal(entity.min_cash_reserve_usd),
        source_limits_by_code=limits_map,
    )
