"""Core Treasury, Auth, Liquidity, Funding, and FX API routes."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.audit.audit_service import record_audit
from app.compliance.policy_engine import evaluate_funding_plan_compliance
from app.core.money import d_to_float, round_money, to_decimal
from app.core.security import create_access_token, verify_password
from app.database.init_db import seed_database
from app.database.session import get_db
from app.financial_engine.fx import calculate_fx_stress, convert_currency
from app.financial_engine.liquidity import compute_global_treasury_summary, forecast_entity_liquidity
from app.financial_engine.verification import verify_funding_plan
from app.models.entities import (
    AccountBalance,
    Approval,
    BankAccount,
    CashFlow,
    DataSource,
    FXExposure,
    FXQuote,
    FinancialEvent,
    FundingAllocation,
    FundingPlan,
    FundingSource,
    Investigation,
    LegalEntity,
    Organization,
    Transaction,
    User,
)
from app.optimization.optimizer import optimize_funding

router = APIRouter()


class LoginRequest(BaseModel):
    email: str
    password: str


class DemoSwitchRoleRequest(BaseModel):
    email: str


@router.post("/auth/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=body.email.strip().lower(), is_active=True).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    token = create_access_token({"sub": user.id, "role": user.role, "email": user.email})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "title": user.title,
        },
    }


@router.post("/auth/demo-switch")
def demo_switch_user(body: DemoSwitchRoleRequest, db: Session = Depends(get_db)):
    """Controlled demo role switcher for hackathon walkthroughs (synthetically seeded users only)."""
    user = db.query(User).filter_by(email=body.email.strip().lower(), is_active=True).first()
    if not user:
        raise HTTPException(status_code=404, detail="Demo user not found.")
    token = create_access_token({"sub": user.id, "role": user.role, "email": user.email})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "title": user.title,
        },
    }


@router.get("/auth/me")
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    demo_users = db.query(User).filter_by(is_active=True).order_by(User.role.asc()).all()
    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "title": user.title,
        },
        "available_demo_users": [
            {"email": u.email, "full_name": u.full_name, "role": u.role, "title": u.title}
            for u in demo_users
        ],
    }


@router.get("/organizations")
def list_organizations(db: Session = Depends(get_db)):
    orgs = db.query(Organization).all()
    return [
        {
            "id": o.id,
            "name": o.name,
            "code": o.code,
            "base_currency": o.base_currency,
            "description": o.description,
            "is_synthetic": o.is_synthetic,
        }
        for o in orgs
    ]


@router.get("/entities")
def list_entities(
    country_code: Optional[str] = None,
    currency: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(LegalEntity)
    if country_code:
        q = q.filter(LegalEntity.country_code == country_code.upper())
    if currency:
        q = q.filter(LegalEntity.functional_currency == currency.upper())
    entities = q.order_by(LegalEntity.code.asc()).all()
    result = []
    for ent in entities:
        fc = forecast_entity_liquidity(db, ent, horizon_days=30)
        result.append(
            {
                "id": ent.id,
                "code": ent.code,
                "name": ent.name,
                "country_code": ent.country_code,
                "functional_currency": ent.functional_currency,
                "entity_type": ent.entity_type,
                "min_cash_reserve_usd": d_to_float(ent.min_cash_reserve_usd),
                "borrowing_limit_usd": d_to_float(ent.borrowing_limit_usd),
                "opening_cash_usd": fc["opening_balance_usd"],
                "obligations_30d_usd": fc["total_outflows_usd"],
                "inflows_30d_usd": fc["total_inflows_usd"],
                "required_funding_usd": fc["required_funding_usd"],
                "surplus_usd": fc["expected_surplus_usd"],
                "first_breach_day": fc["first_breach_day"],
                "risk_status": fc["risk_status"],
                "is_synthetic": ent.is_synthetic,
            }
        )
    return result


@router.get("/accounts")
def list_accounts(
    entity_code: Optional[str] = None,
    currency: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(BankAccount).join(LegalEntity)
    if entity_code:
        q = q.filter(LegalEntity.code == entity_code.upper())
    if currency:
        q = q.filter(BankAccount.currency == currency.upper())
    accounts = q.order_by(LegalEntity.code.asc(), BankAccount.account_number.asc()).all()
    out = []
    for acc in accounts:
        bal = (
            db.query(AccountBalance)
            .filter(AccountBalance.account_id == acc.id)
            .order_by(AccountBalance.as_of_date.desc())
            .first()
        )
        out.append(
            {
                "id": acc.id,
                "entity_id": acc.entity_id,
                "entity_code": acc.entity.code,
                "entity_name": acc.entity.name,
                "account_number": acc.account_number,
                "account_name": acc.account_name,
                "bank_name": acc.bank_name,
                "currency": acc.currency,
                "account_type": acc.account_type,
                "balance_local": d_to_float(bal.balance_local) if bal else 0.0,
                "balance_usd": d_to_float(bal.balance_usd) if bal else 0.0,
                "fx_rate_to_usd": float(bal.fx_rate_to_usd) if bal else 1.0,
                "as_of_date": bal.as_of_date.isoformat() if bal else None,
                "is_synthetic": acc.is_synthetic,
            }
        )
    return out


@router.get("/transactions")
def list_transactions(
    entity_code: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = Query(default=60, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    q = db.query(Transaction).join(LegalEntity)
    if entity_code:
        q = q.filter(LegalEntity.code == entity_code.upper())
    if category:
        q = q.filter(Transaction.category == category)
    total = q.count()
    rows = q.order_by(Transaction.txn_date.desc()).offset(offset).limit(limit).all()
    entity_codes = {e.id: e.code for e in db.query(LegalEntity).all()}
    return {
        "total": total,
        "items": [
            {
                "id": r.id,
                "entity_code": entity_codes.get(r.entity_id, ""),
                "txn_date": r.txn_date.isoformat(),
                "category": r.category,
                "description": r.description,
                "amount_local": d_to_float(r.amount_local),
                "amount_usd": d_to_float(r.amount_usd),
                "currency": r.currency,
                "counterparty": r.counterparty,
                "direction": r.direction,
                "is_synthetic": r.is_synthetic,
            }
            for r in rows
        ],
    }


@router.get("/cashflows")
def list_cashflows(
    entity_code: Optional[str] = None,
    horizon_days: int = Query(default=90, ge=1, le=180),
    category: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(CashFlow).join(LegalEntity).filter(CashFlow.day_offset <= horizon_days)
    if entity_code:
        q = q.filter(LegalEntity.code == entity_code.upper())
    if category:
        q = q.filter(CashFlow.category == category)
    rows = q.order_by(CashFlow.day_offset.asc(), LegalEntity.code.asc()).all()
    entity_codes = {e.id: e.code for e in db.query(LegalEntity).all()}
    return [
        {
            "id": r.id,
            "entity_code": entity_codes.get(r.entity_id, ""),
            "flow_date": r.flow_date.isoformat(),
            "day_offset": r.day_offset,
            "category": r.category,
            "description": r.description,
            "amount_usd": d_to_float(r.amount_usd),
            "amount_local": d_to_float(r.amount_local),
            "currency": r.currency,
            "status": r.status,
            "counterparty": r.counterparty,
            "confidence": float(r.confidence),
            "is_synthetic": r.is_synthetic,
        }
        for r in rows
    ]


@router.get("/treasury/dashboard")
def get_dashboard(
    horizon_days: int = Query(default=30, ge=7, le=90),
    entity_code: Optional[str] = None,
    country_code: Optional[str] = None,
    currency: Optional[str] = None,
    db: Session = Depends(get_db),
):
    summary = compute_global_treasury_summary(db, horizon_days=horizon_days)

    # Always keep group baseline for the guided demo story strip
    summary["group_global_cash_usd"] = summary["total_global_cash_usd"]
    summary["group_obligations_usd"] = summary["total_obligations_usd"]
    summary["group_net_liquidity_position_usd"] = summary["net_liquidity_position_usd"]
    summary["group_funding_required_usd"] = summary["total_funding_required_usd"]

    # Apply optional dashboard filters cleanly across KPIs, charts, and tables
    if entity_code or country_code or currency:
        filtered = [
            e for e in summary["cash_by_entity"]
            if (not entity_code or e["code"] == entity_code.upper())
            and (not country_code or e["country_code"] == country_code.upper())
            and (not currency or e["currency"] == currency.upper())
        ]
        summary["filtered_entities"] = filtered
        summary["total_global_cash_usd"] = round(sum(e["cash_usd"] for e in filtered), 2)
        summary["total_obligations_usd"] = round(sum(e["obligations_usd"] for e in filtered), 2)
        summary["total_scheduled_inflows_usd"] = round(sum(e["inflows_usd"] for e in filtered), 2)
        summary["net_liquidity_position_usd"] = round(summary["total_global_cash_usd"] - summary["total_obligations_usd"], 2)
        summary["available_surplus_usd"] = round(sum(e["surplus_usd"] for e in filtered), 2)
        summary["total_funding_required_usd"] = round(sum(e["required_funding_usd"] for e in filtered), 2)
        summary["entities_at_risk"] = [e for e in filtered if e["risk_status"] in ("warning", "critical")]
    else:
        summary["filtered_entities"] = summary["cash_by_entity"]

    allowed_entity_codes = {e["code"] for e in summary["filtered_entities"]}

    # Liquidity trend for filtered entities across horizon
    entities = db.query(LegalEntity).all()
    agg_by_day: Dict[int, Dict[str, Any]] = {}
    for ent in entities:
        if ent.code not in allowed_entity_codes:
            continue
        fc = forecast_entity_liquidity(db, ent, horizon_days=horizon_days)
        for pt in fc["timeline"]:
            d = pt["day"]
            if d not in agg_by_day:
                agg_by_day[d] = {"day": d, "date": pt["date"], "total_balance_usd": 0.0, "total_min_reserve_usd": 0.0}
            agg_by_day[d]["total_balance_usd"] = round(agg_by_day[d]["total_balance_usd"] + pt["closing_balance_usd"], 2)
            agg_by_day[d]["total_min_reserve_usd"] = round(agg_by_day[d]["total_min_reserve_usd"] + pt["min_reserve_usd"], 2)
    summary["liquidity_trend"] = [agg_by_day[d] for d in sorted(agg_by_day.keys())]

    # Upcoming obligations (respecting active filters)
    upcoming_q = (
        db.query(CashFlow)
        .join(LegalEntity)
        .filter(CashFlow.amount_usd < 0, CashFlow.day_offset <= horizon_days)
    )
    if entity_code:
        upcoming_q = upcoming_q.filter(LegalEntity.code == entity_code.upper())
    if country_code:
        upcoming_q = upcoming_q.filter(LegalEntity.country_code == country_code.upper())
    if currency:
        upcoming_q = upcoming_q.filter(LegalEntity.functional_currency == currency.upper())
    upcoming_q = upcoming_q.order_by(CashFlow.day_offset.asc()).limit(10).all()
    ec_map = {e.id: e.code for e in entities}
    summary["upcoming_obligations"] = [
        {
            "id": cf.id,
            "entity_code": ec_map.get(cf.entity_id, ""),
            "day_offset": cf.day_offset,
            "flow_date": cf.flow_date.isoformat(),
            "category": cf.category,
            "description": cf.description,
            "amount_usd": d_to_float(cf.amount_usd),
            "counterparty": cf.counterparty,
        }
        for cf in upcoming_q
    ]

    # Pending approvals, alerts, recent investigations, funding utilization
    pending_approvals = db.query(Approval).filter(Approval.status == "pending").order_by(Approval.requested_at.desc()).all()
    summary["pending_approvals_count"] = len(pending_approvals)
    summary["pending_approvals"] = [
        {
            "id": a.id,
            "title": a.title,
            "required_funding_usd": d_to_float(a.required_funding_usd),
            "estimated_cost_usd": d_to_float(a.estimated_cost_usd),
            "status": a.status,
            "requested_by": a.requested_by,
            "requested_at": a.requested_at.isoformat(),
        }
        for a in pending_approvals[:5]
    ]

    recent_events = db.query(FinancialEvent).order_by(FinancialEvent.created_at.desc()).limit(6).all()
    summary["recent_activity"] = [
        {
            "id": ev.id,
            "event_type": ev.event_type,
            "severity": ev.severity,
            "title": ev.title,
            "description": ev.description,
            "amount_usd": d_to_float(ev.amount_usd) if ev.amount_usd is not None else None,
            "event_date": ev.event_date.isoformat(),
        }
        for ev in recent_events
    ]

    recent_invs = db.query(Investigation).order_by(Investigation.started_at.desc()).limit(5).all()
    summary["recent_investigations"] = [
        {
            "id": inv.id,
            "title": inv.title,
            "status": inv.status,
            "execution_mode": inv.execution_mode,
            "verification_status": inv.verification_status,
            "compliance_status": inv.compliance_status,
            "started_at": inv.started_at.isoformat(),
        }
        for inv in recent_invs
    ]

    # Funding source utilization snapshot from latest plan
    latest_plan = db.query(FundingPlan).order_by(FundingPlan.created_at.desc()).first()
    sources = db.query(FundingSource).order_by(FundingSource.priority_rank.asc()).all()
    alloc_by_code = {}
    if latest_plan:
        for al in latest_plan.allocations:
            alloc_by_code[al.source_code] = d_to_float(al.allocated_amount_usd)
    summary["funding_utilization"] = [
        {
            "code": s.code,
            "name": s.name,
            "source_type": s.source_type,
            "max_available_usd": d_to_float(s.max_available_usd),
            "utilized_usd": alloc_by_code.get(s.code, 0.0),
            "annual_interest_rate": float(s.annual_interest_rate),
        }
        for s in sources
    ]

    # FX exposure breakdown
    exposures = db.query(FXExposure).all()
    quotes = {(q.base_currency, q.quote_currency): to_decimal(q.rate) for q in db.query(FXQuote).all()}
    fx_breakdown = []
    for ex in exposures:
        amt = to_decimal(ex.amount)
        usd_val = amt if ex.exposure_currency == "USD" else round_money(amt * quotes.get((ex.exposure_currency, "USD"), Decimal("1.0")))
        fx_breakdown.append({
            "exposure_name": ex.exposure_name,
            "currency": ex.exposure_currency,
            "reporting_currency": ex.reporting_currency,
            "amount_local": d_to_float(amt),
            "amount_usd_equiv": d_to_float(usd_val),
            "hedge_ratio": float(ex.hedge_ratio),
        })
    summary["fx_exposure_breakdown"] = fx_breakdown

    # Data sources transparency
    summary["data_sources"] = [
        {"name": ds.name, "source_type": ds.source_type, "freshness": ds.freshness, "is_synthetic": ds.is_synthetic}
        for ds in db.query(DataSource).all()
    ]
    return summary


@router.get("/liquidity/forecast")
def get_liquidity_forecast(
    entity_code: str = Query(default="US"),
    horizon_days: int = Query(default=30, ge=7, le=90),
    warning_buffer_usd: float = Query(default=0.0, ge=0.0),
    db: Session = Depends(get_db),
):
    ent = db.query(LegalEntity).filter_by(code=entity_code.upper()).first()
    if not ent:
        raise HTTPException(status_code=404, detail=f"Entity '{entity_code}' not found.")
    return forecast_entity_liquidity(
        db,
        ent,
        horizon_days=horizon_days,
        warning_buffer_usd=Decimal(str(warning_buffer_usd)),
    )


@router.get("/liquidity/overview")
def get_liquidity_overview(horizon_days: int = Query(default=30, ge=7, le=90), db: Session = Depends(get_db)):
    entities = db.query(LegalEntity).order_by(LegalEntity.code.asc()).all()
    return [forecast_entity_liquidity(db, ent, horizon_days=horizon_days) for ent in entities]


# ---- Funding Sources & Optimizer ----

class FundingSourceUpdate(BaseModel):
    max_available_usd: Optional[float] = Field(default=None, ge=0)
    annual_interest_rate: Optional[float] = Field(default=None, ge=0, le=1)
    variable_fee_rate: Optional[float] = Field(default=None, ge=0, le=0.5)
    fixed_fee_usd: Optional[float] = Field(default=None, ge=0)
    is_active: Optional[bool] = None


class OptimizeRequest(BaseModel):
    entity_code: str = "US"
    required_amount_usd: Optional[float] = Field(default=None, gt=0)
    duration_days: int = Field(default=30, ge=1, le=180)
    custom_source_limits: Optional[Dict[str, float]] = None
    custom_rates: Optional[Dict[str, float]] = None
    persist_plan: bool = True


@router.get("/funding/sources")
def list_funding_sources(db: Session = Depends(get_db)):
    rows = db.query(FundingSource).order_by(FundingSource.priority_rank.asc()).all()
    return [
        {
            "id": r.id,
            "code": r.code,
            "name": r.name,
            "source_type": r.source_type,
            "currency": r.currency,
            "max_available_usd": d_to_float(r.max_available_usd),
            "annual_interest_rate": float(r.annual_interest_rate),
            "variable_fee_rate": float(r.variable_fee_rate),
            "fixed_fee_usd": d_to_float(r.fixed_fee_usd),
            "max_duration_days": r.max_duration_days,
            "priority_rank": r.priority_rank,
            "policy_notes": r.policy_notes,
            "is_active": r.is_active,
            "is_synthetic": r.is_synthetic,
        }
        for r in rows
    ]


@router.patch("/funding/sources/{source_code}")
def update_funding_source(
    source_code: str,
    body: FundingSourceUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    src = db.query(FundingSource).filter_by(code=source_code.upper()).first()
    if not src:
        raise HTTPException(status_code=404, detail=f"Funding source '{source_code}' not found.")
    prev = {
        "max_available_usd": d_to_float(src.max_available_usd),
        "annual_interest_rate": float(src.annual_interest_rate),
        "variable_fee_rate": float(src.variable_fee_rate),
        "fixed_fee_usd": d_to_float(src.fixed_fee_usd),
        "is_active": src.is_active,
    }
    if body.max_available_usd is not None:
        src.max_available_usd = round_money(body.max_available_usd)
    if body.annual_interest_rate is not None:
        src.annual_interest_rate = to_decimal(body.annual_interest_rate)
    if body.variable_fee_rate is not None:
        src.variable_fee_rate = to_decimal(body.variable_fee_rate)
    if body.fixed_fee_usd is not None:
        src.fixed_fee_usd = round_money(body.fixed_fee_usd)
    if body.is_active is not None:
        src.is_active = body.is_active
    db.commit()
    db.refresh(src)
    record_audit(
        db=db,
        actor=user.email,
        actor_role=user.role,
        event_type="funding_source_updated",
        resource_type="funding_source",
        resource_id=src.id,
        previous_state=prev,
        new_state={
            "max_available_usd": d_to_float(src.max_available_usd),
            "annual_interest_rate": float(src.annual_interest_rate),
            "variable_fee_rate": float(src.variable_fee_rate),
            "fixed_fee_usd": d_to_float(src.fixed_fee_usd),
            "is_active": src.is_active,
        },
        details=f"Updated funding source {src.code} parameters.",
    )
    return {
        "code": src.code,
        "name": src.name,
        "max_available_usd": d_to_float(src.max_available_usd),
        "annual_interest_rate": float(src.annual_interest_rate),
        "variable_fee_rate": float(src.variable_fee_rate),
        "fixed_fee_usd": d_to_float(src.fixed_fee_usd),
        "is_active": src.is_active,
    }


@router.post("/funding/optimize")
def run_funding_optimization(
    body: OptimizeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ent = db.query(LegalEntity).filter_by(code=body.entity_code.upper()).first()
    if not ent:
        raise HTTPException(status_code=404, detail=f"Entity '{body.entity_code}' not found.")
    fc = forecast_entity_liquidity(db, ent, horizon_days=30)
    required = body.required_amount_usd if body.required_amount_usd is not None else fc["required_funding_usd"]

    rows = db.query(FundingSource).order_by(FundingSource.priority_rank.asc()).all()
    sources = []
    limits_map: Dict[str, Decimal] = {}
    for r in rows:
        cap = to_decimal(r.max_available_usd)
        rate = to_decimal(r.annual_interest_rate)
        if body.custom_source_limits and r.code in body.custom_source_limits:
            cap = round_money(body.custom_source_limits[r.code])
        if body.custom_rates and r.code in body.custom_rates:
            rate = to_decimal(body.custom_rates[r.code])
        limits_map[r.code] = cap
        sources.append({
            "id": r.id,
            "code": r.code,
            "name": r.name,
            "source_type": r.source_type,
            "currency": r.currency,
            "max_available_usd": d_to_float(cap),
            "annual_interest_rate": float(rate),
            "variable_fee_rate": float(to_decimal(r.variable_fee_rate)),
            "fixed_fee_usd": d_to_float(r.fixed_fee_usd),
            "max_duration_days": r.max_duration_days,
            "is_active": r.is_active,
        })

    opt = optimize_funding(
        required_amount_usd=required,
        sources=sources,
        duration_days=body.duration_days,
        entity_borrowing_limit_usd=to_decimal(ent.borrowing_limit_usd),
    )

    verification = verify_funding_plan(
        required_amount_usd=required,
        allocations=opt["allocations"],
        reported_total_cost_usd=opt["total_cost_usd"],
        duration_days=body.duration_days,
        min_projected_balance_before_funding_usd=fc["min_projected_balance_usd"],
        min_reserve_usd=to_decimal(ent.min_cash_reserve_usd),
        source_limits_by_code=limits_map,
    ) if opt["solver_status"] in ("OPTIMAL", "FEASIBLE") else {"verified": False, "status": "rejected", "issues": [opt["explanation"]], "checks": []}

    post_min = round_money(fc["min_projected_balance_usd"]) + round_money(opt["allocated_amount_usd"])
    compliance = evaluate_funding_plan_compliance(
        db=db,
        required_funding_usd=required,
        allocations=opt["allocations"],
        entity_min_reserve_usd=to_decimal(ent.min_cash_reserve_usd),
        post_funding_min_balance_usd=post_min,
        external_borrowing_limit_usd=to_decimal(ent.borrowing_limit_usd),
    )

    plan_id = None
    if body.persist_plan and opt["solver_status"] in ("OPTIMAL", "FEASIBLE"):
        fp = FundingPlan(
            entity_id=ent.id,
            plan_name=f"{ent.code} {body.duration_days}d Optimization ({datetime.now(timezone.utc).strftime('%H:%M:%S')})",
            required_amount_usd=round_money(required),
            allocated_amount_usd=round_money(opt["allocated_amount_usd"]),
            duration_days=body.duration_days,
            total_cost_usd=round_money(opt["total_cost_usd"]),
            alternative_cost_usd=round_money(opt["alternative_bank_only_cost_usd"]),
            savings_usd=round_money(opt["savings_usd"]),
            solver_status=opt["solver_status"],
            feasibility_status=opt["feasibility_status"],
            assumptions_json=opt["assumptions"],
            constraints_json=opt["constraints"],
            explanation=opt["explanation"],
            verification_passed=verification["verified"],
        )
        db.add(fp)
        db.flush()
        plan_id = fp.id
        for a in opt["allocations"]:
            db.add(
                FundingAllocation(
                    funding_plan_id=fp.id,
                    funding_source_id=a.get("funding_source_id"),
                    source_name=a["source_name"],
                    source_code=a["source_code"],
                    allocated_amount_usd=round_money(a["allocated_amount_usd"]),
                    annual_interest_rate=to_decimal(a["annual_interest_rate"]),
                    variable_fee_rate=to_decimal(a["variable_fee_rate"]),
                    fixed_fee_usd=round_money(a["fixed_fee_usd"]),
                    interest_cost_usd=round_money(a["interest_cost_usd"]),
                    variable_fee_cost_usd=round_money(a["variable_fee_cost_usd"]),
                    total_cost_usd=round_money(a["total_cost_usd"]),
                )
            )
        db.commit()
        record_audit(
            db=db,
            actor=user.email,
            actor_role=user.role,
            event_type="funding_optimization_run",
            resource_type="funding_plan",
            resource_id=plan_id,
            new_state={"required_usd": required, "total_cost_usd": opt["total_cost_usd"], "savings_usd": opt["savings_usd"]},
            details=opt["explanation"],
        )

    return {
        "funding_plan_id": plan_id,
        "entity_code": ent.code,
        "optimization": opt,
        "verification": verification,
        "compliance": compliance,
    }


@router.get("/funding/plans")
def list_funding_plans(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)):
    plans = db.query(FundingPlan).order_by(FundingPlan.created_at.desc()).limit(limit).all()
    ec_map = {e.id: e.code for e in db.query(LegalEntity).all()}
    return [
        {
            "id": p.id,
            "entity_code": ec_map.get(p.entity_id, ""),
            "plan_name": p.plan_name,
            "required_amount_usd": d_to_float(p.required_amount_usd),
            "allocated_amount_usd": d_to_float(p.allocated_amount_usd),
            "duration_days": p.duration_days,
            "total_cost_usd": d_to_float(p.total_cost_usd),
            "alternative_cost_usd": d_to_float(p.alternative_cost_usd),
            "savings_usd": d_to_float(p.savings_usd),
            "solver_status": p.solver_status,
            "verification_passed": p.verification_passed,
            "explanation": p.explanation,
            "created_at": p.created_at.isoformat(),
            "allocations": [
                {
                    "source_code": a.source_code,
                    "source_name": a.source_name,
                    "allocated_amount_usd": d_to_float(a.allocated_amount_usd),
                    "total_cost_usd": d_to_float(a.total_cost_usd),
                }
                for a in p.allocations
            ],
        }
        for p in plans
    ]


# ---- FX Intelligence ----

class FXStressRequest(BaseModel):
    base_currency: str = "USD"
    quote_currency: str = "SGD"
    amount: float = Field(default=3500000.0, gt=0)
    base_rate: Optional[float] = Field(default=None, gt=0)
    stress_rate: float = Field(default=1.46, gt=0)
    hedge_ratio: float = Field(default=0.0, ge=0, le=1)


class FXConvertRequest(BaseModel):
    amount: float = Field(..., gt=0)
    from_currency: str = "USD"
    to_currency: str = "SGD"


@router.get("/fx/quotes")
def list_fx_quotes(db: Session = Depends(get_db)):
    rows = db.query(FXQuote).order_by(FXQuote.base_currency.asc(), FXQuote.quote_currency.asc()).all()
    return [
        {
            "id": q.id,
            "pair": f"{q.base_currency}/{q.quote_currency}",
            "base_currency": q.base_currency,
            "quote_currency": q.quote_currency,
            "rate": float(q.rate),
            "as_of_date": q.as_of_date.isoformat(),
            "is_synthetic": q.is_synthetic,
            "freshness": q.freshness,
            "notes": q.notes,
        }
        for q in rows
    ]


@router.get("/fx/exposures")
def list_fx_exposures(db: Session = Depends(get_db)):
    rows = db.query(FXExposure).all()
    ec_map = {e.id: e.code for e in db.query(LegalEntity).all()}
    quotes = {(q.base_currency, q.quote_currency): to_decimal(q.rate) for q in db.query(FXQuote).all()}
    out = []
    for ex in rows:
        amt = to_decimal(ex.amount)
        rate_to_usd = Decimal("1.0") if ex.exposure_currency == "USD" else quotes.get((ex.exposure_currency, "USD"), Decimal("1.0"))
        usd_eq = round_money(amt * rate_to_usd)
        unhedged_usd = round_money(usd_eq * (Decimal("1.0") - to_decimal(ex.hedge_ratio)))
        out.append({
            "id": ex.id,
            "entity_code": ec_map.get(ex.entity_id, ""),
            "exposure_name": ex.exposure_name,
            "exposure_currency": ex.exposure_currency,
            "reporting_currency": ex.reporting_currency,
            "amount": d_to_float(amt),
            "usd_equivalent": d_to_float(usd_eq),
            "unhedged_usd_equivalent": d_to_float(unhedged_usd),
            "exposure_type": ex.exposure_type,
            "hedge_ratio": float(ex.hedge_ratio),
            "maturity_date": ex.maturity_date.isoformat() if ex.maturity_date else None,
            "is_synthetic": ex.is_synthetic,
        })
    return out


@router.post("/fx/stress-test")
def run_fx_stress(body: FXStressRequest, db: Session = Depends(get_db)):
    base_rate = body.base_rate
    if base_rate is None:
        quote = db.query(FXQuote).filter_by(base_currency=body.base_currency.upper(), quote_currency=body.quote_currency.upper()).first()
        if not quote:
            raise HTTPException(status_code=404, detail=f"No quote found for {body.base_currency}/{body.quote_currency}.")
        base_rate = float(quote.rate)
    return calculate_fx_stress(
        amount=body.amount,
        base_currency=body.base_currency,
        quote_currency=body.quote_currency,
        base_rate=base_rate,
        stress_rate=body.stress_rate,
        hedge_ratio=body.hedge_ratio,
    )


@router.post("/fx/convert")
def fx_convert(body: FXConvertRequest, db: Session = Depends(get_db)):
    if body.from_currency.upper() == body.to_currency.upper():
        return convert_currency(body.amount, body.from_currency, body.to_currency, 1.0)
    quote = db.query(FXQuote).filter_by(base_currency=body.from_currency.upper(), quote_currency=body.to_currency.upper()).first()
    if quote:
        rate = quote.rate
    else:
        q1 = db.query(FXQuote).filter_by(base_currency=body.from_currency.upper(), quote_currency="USD").first()
        q2 = db.query(FXQuote).filter_by(base_currency="USD", quote_currency=body.to_currency.upper()).first()
        if q1 and q2:
            rate = to_decimal(q1.rate) * to_decimal(q2.rate)
        else:
            raise HTTPException(status_code=404, detail=f"Conversion pair {body.from_currency}/{body.to_currency} unavailable.")
    return convert_currency(body.amount, body.from_currency, body.to_currency, rate)


# ---- Demo Reset & Health ----

@router.post("/demo/reset")
def reset_demo_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    result = seed_database(db, force_reset=True)
    return {"message": "Deterministic synthetic demonstration data restored.", **result}


@router.post("/funding/verify-demo-tamper")
def verify_demo_tamper(body: OptimizeRequest, db: Session = Depends(get_db)):
    """Demonstrates the independent Verification Agent rejecting a tampered LLM/reported cost."""
    ent = db.query(LegalEntity).filter_by(code=body.entity_code.upper()).first()
    if not ent:
        raise HTTPException(status_code=404, detail=f"Entity '{body.entity_code}' not found.")
    fc = forecast_entity_liquidity(db, ent, horizon_days=30)
    required = body.required_amount_usd if body.required_amount_usd is not None else fc["required_funding_usd"]
    rows = db.query(FundingSource).order_by(FundingSource.priority_rank.asc()).all()
    sources = []
    limits_map: Dict[str, Decimal] = {}
    for r in rows:
        cap = round_money(body.custom_source_limits[r.code]) if (body.custom_source_limits and r.code in body.custom_source_limits) else to_decimal(r.max_available_usd)
        limits_map[r.code] = cap
        sources.append({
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
            "is_active": r.is_active,
        })
    opt = optimize_funding(required_amount_usd=required, sources=sources, duration_days=body.duration_days)
    tampered_reported_cost = max(0.0, opt["total_cost_usd"] - 5000.0)
    verification = verify_funding_plan(
        required_amount_usd=required,
        allocations=opt["allocations"],
        reported_total_cost_usd=tampered_reported_cost,
        duration_days=body.duration_days,
        min_projected_balance_before_funding_usd=fc["min_projected_balance_usd"],
        min_reserve_usd=to_decimal(ent.min_cash_reserve_usd),
        source_limits_by_code=limits_map,
    )
    return {
        "tampered_reported_cost_usd": round(tampered_reported_cost, 2),
        "actual_cost_usd": opt["total_cost_usd"],
        "verification": verification,
    }


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    from app.agents.llm_provider import probe_ollama_status
    from app.core.config import get_settings
    settings = get_settings()
    llm = probe_ollama_status(timeout_s=0.5)
    try:
        entity_count = db.query(LegalEntity).count()
        db_ok = True
    except Exception:
        entity_count = 0
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "service": "TREZORA AI API",
        "base_date": settings.DEMO_BASE_DATE,
        "database_ok": db_ok,
        "entities_loaded": entity_count,
        "llm": llm.to_dict(),
        "synthetic_data_mode": True,
    }
