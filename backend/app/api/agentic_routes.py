"""Agentic AI, Scenario Lab, Compliance, Approvals, Audit, and Reports API routes."""
from datetime import datetime, timezone
from decimal import Decimal
import json
import queue
import threading
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.copilot import answer_copilot_query
from app.agents.llm_provider import probe_ollama_status
from app.agents.orchestrator import run_multi_agent_investigation
from app.api.deps import get_current_user, require_permission
from app.audit.audit_service import record_audit
from app.compliance.policy_engine import search_internal_policies
from app.core.money import d_to_float, round_money, to_decimal
from app.database.session import SessionLocal, get_db
from app.financial_engine.fx import calculate_fx_stress
from app.financial_engine.liquidity import compute_forecast_from_flows, compute_global_treasury_summary, forecast_entity_liquidity
from app.financial_engine.verification import verify_funding_plan
from app.models.entities import (
    AgentRun,
    AgentToolLog,
    Approval,
    AuditLog,
    CashFlow,
    FundingPlan,
    FundingSource,
    Investigation,
    LegalEntity,
    Organization,
    RegulatoryDocument,
    Report,
    Scenario,
    ScenarioResult,
    TreasuryPolicy,
    User,
)
from app.optimization.optimizer import optimize_funding
from app.schemas.agents import InvestigationRequest

router = APIRouter()


# ---- Multi-Agent AI Command Center ----

@router.get("/agents/status")
def get_agents_status():
    return {
        "llm": probe_ollama_status(timeout_s=0.8).to_dict(),
        "registered_agents": [
            {"name": "Treasury Manager Agent", "role": "Orchestrator & Investigation Planner"},
            {"name": "Cash Flow Agent", "role": "Transaction & Scheduled Flow Inspector"},
            {"name": "Liquidity Agent", "role": "Balance, Gap & Global Surplus Evaluator"},
            {"name": "FX Risk Agent", "role": "Currency Exposure & Stress Test Analyst"},
            {"name": "Funding Agent", "role": "Source Discovery & Eligibility Evaluator"},
            {"name": "Optimization Agent", "role": "Google OR-Tools Minimum-Cost Solver"},
            {"name": "Compliance Agent", "role": "Internal Corporate Policy Validator"},
            {"name": "Verification Agent", "role": "Independent Decimal Recalculation Auditor"},
            {"name": "Reporting Agent", "role": "Executive Summary & Proposal Packager"},
        ],
    }


@router.post("/agents/investigate")
def trigger_investigation(
    body: InvestigationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return run_multi_agent_investigation(
        db=db,
        user_query=body.query,
        entity_code=body.entity_code,
        horizon_days=body.horizon_days,
        duration_days=body.duration_days,
        fx_stress_rate=body.fx_stress_rate,
        custom_source_limits=body.custom_source_limits,
        auto_submit_approval=body.auto_submit_approval,
        triggered_by=user.email,
    )


@router.post("/agents/investigate/stream")
def stream_investigation(
    body: InvestigationRequest,
    user: User = Depends(get_current_user),
):
    """Real Server-Sent Events (SSE) stream emitting genuine agent & tool execution events."""
    event_q: queue.Queue = queue.Queue()
    result_holder: Dict[str, Any] = {}

    def worker():
        worker_db = SessionLocal()
        try:
            res = run_multi_agent_investigation(
                db=worker_db,
                user_query=body.query,
                entity_code=body.entity_code,
                horizon_days=body.horizon_days,
                duration_days=body.duration_days,
                fx_stress_rate=body.fx_stress_rate,
                custom_source_limits=body.custom_source_limits,
                auto_submit_approval=body.auto_submit_approval,
                triggered_by=user.email,
                event_callback=lambda evt: event_q.put(evt),
            )
            result_holder["result"] = res
        except Exception as exc:
            event_q.put({"event": "error", "message": f"{type(exc).__name__}: {exc}"})
        finally:
            worker_db.close()
            event_q.put(None)

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()

    def gen():
        while True:
            item = event_q.get()
            if item is None:
                if "result" in result_holder:
                    yield f"event: complete\ndata: {json.dumps(result_holder['result'])}\n\n"
                break
            ev_name = item.get("event", "message")
            yield f"event: {ev_name}\ndata: {json.dumps(item)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


@router.get("/agents/investigations")
def list_investigations(limit: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)):
    rows = db.query(Investigation).order_by(Investigation.started_at.desc()).limit(limit).all()
    return [
        {
            "id": inv.id,
            "title": inv.title,
            "user_query": inv.user_query,
            "status": inv.status,
            "execution_mode": inv.execution_mode,
            "llm_model": inv.llm_model,
            "verification_status": inv.verification_status,
            "compliance_status": inv.compliance_status,
            "retry_count": inv.retry_count,
            "summary": inv.summary,
            "triggered_by": inv.triggered_by,
            "started_at": inv.started_at.isoformat(),
            "completed_at": inv.completed_at.isoformat() if inv.completed_at else None,
        }
        for inv in rows
    ]


@router.get("/agents/investigations/{investigation_id}")
def get_investigation_detail(investigation_id: str, db: Session = Depends(get_db)):
    inv = db.query(Investigation).filter_by(id=investigation_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    runs = db.query(AgentRun).filter_by(investigation_id=inv.id).order_by(AgentRun.started_at.asc()).all()
    return {
        "id": inv.id,
        "title": inv.title,
        "user_query": inv.user_query,
        "status": inv.status,
        "execution_mode": inv.execution_mode,
        "llm_model": inv.llm_model,
        "plan": inv.plan_json,
        "summary": inv.summary,
        "recommendation": inv.recommendation_json,
        "verification_status": inv.verification_status,
        "compliance_status": inv.compliance_status,
        "retry_count": inv.retry_count,
        "triggered_by": inv.triggered_by,
        "started_at": inv.started_at.isoformat(),
        "completed_at": inv.completed_at.isoformat() if inv.completed_at else None,
        "agent_runs": [
            {
                "id": r.id,
                "agent_name": r.agent_name,
                "status": r.status,
                "attempt": r.attempt,
                "reasoning_summary": r.reasoning_summary,
                "structured_output": r.structured_output,
                "evidence_refs": r.evidence_refs or [],
                "error_message": r.error_message,
                "started_at": r.started_at.isoformat(),
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "tool_logs": [
                    {
                        "id": t.id,
                        "tool_name": t.tool_name,
                        "tool_input": t.tool_input,
                        "tool_output": t.tool_output,
                        "status": t.status,
                        "duration_ms": t.duration_ms,
                        "error_message": t.error_message,
                        "executed_at": t.executed_at.isoformat(),
                    }
                    for t in db.query(AgentToolLog).filter_by(agent_run_id=r.id).order_by(AgentToolLog.executed_at.asc()).all()
                ],
            }
            for r in runs
        ],
    }


# ---- AI Copilot ----

class CopilotQueryRequest(BaseModel):
    question: str = Field(..., min_length=2)


@router.post("/copilot/query")
def copilot_query(body: CopilotQueryRequest, db: Session = Depends(get_db)):
    return answer_copilot_query(db, body.question)


# ---- Scenario Simulation Lab ----

class ScenarioRunRequest(BaseModel):
    name: str = Field(default="Custom Scenario")
    description: Optional[str] = ""
    entity_code: str = "US"
    horizon_days: int = Field(default=30, ge=7, le=90)
    duration_days: int = Field(default=30, ge=1, le=180)
    min_reserve_usd: Optional[float] = Field(default=None, ge=0)
    cash_flow_delta_usd: float = Field(default=0.0, description="Shift applied to supplier payment / Day 3 outflow")
    payment_delay_days: int = Field(default=0, ge=-5, le=20)
    source_limits: Dict[str, float] = Field(default_factory=dict)  # e.g. {"IC_SG": 1000000}
    source_rates: Dict[str, float] = Field(default_factory=dict)   # e.g. {"EXT_BANK": 0.08}
    fx_stress_rate: float = Field(default=1.46, gt=0)
    save: bool = False


def _evaluate_scenario(db: Session, params: ScenarioRunRequest) -> Dict[str, Any]:
    ent = db.query(LegalEntity).filter_by(code=params.entity_code.upper()).first()
    if not ent:
        raise HTTPException(status_code=404, detail=f"Entity '{params.entity_code}' not found.")
    opening = forecast_entity_liquidity(db, ent, horizon_days=params.horizon_days)["opening_balance_usd"]
    cf_rows = db.query(CashFlow).filter(CashFlow.entity_id == ent.id, CashFlow.day_offset <= params.horizon_days).all()

    flows = []
    for cf in cf_rows:
        amt = to_decimal(cf.amount_usd)
        offset = cf.day_offset
        if cf.category == "supplier_payment" and cf.day_offset == 3:
            amt = amt + to_decimal(params.cash_flow_delta_usd)
            offset = max(0, min(params.horizon_days, offset + params.payment_delay_days))
        flows.append({
            "day_offset": offset,
            "amount_usd": amt,
            "category": cf.category,
            "description": cf.description,
            "counterparty": cf.counterparty,
            "status": cf.status,
        })

    min_res = to_decimal(params.min_reserve_usd) if params.min_reserve_usd is not None else to_decimal(ent.min_cash_reserve_usd)
    fc = compute_forecast_from_flows(
        opening_balance_usd=to_decimal(opening),
        min_reserve_usd=min_res,
        flows=flows,
        horizon_days=params.horizon_days,
    )

    rows = db.query(FundingSource).order_by(FundingSource.priority_rank.asc()).all()
    sources = []
    limits_map: Dict[str, Decimal] = {}
    for r in rows:
        cap = round_money(params.source_limits[r.code]) if r.code in params.source_limits else to_decimal(r.max_available_usd)
        rate = to_decimal(params.source_rates[r.code]) if r.code in params.source_rates else to_decimal(r.annual_interest_rate)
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
        required_amount_usd=fc["required_funding_usd"],
        sources=sources,
        duration_days=params.duration_days,
        entity_borrowing_limit_usd=to_decimal(ent.borrowing_limit_usd),
    )

    ver = verify_funding_plan(
        required_amount_usd=fc["required_funding_usd"],
        allocations=opt["allocations"],
        reported_total_cost_usd=opt["total_cost_usd"],
        duration_days=params.duration_days,
        min_projected_balance_before_funding_usd=fc["min_projected_balance_usd"],
        min_reserve_usd=min_res,
        source_limits_by_code=limits_map,
    ) if opt["solver_status"] in ("OPTIMAL", "FEASIBLE") and fc["required_funding_usd"] > 0 else {"verified": True, "status": "verified", "checks": [], "issues": []}

    fx = calculate_fx_stress(
        amount=Decimal("3500000.00"),
        base_currency="USD",
        quote_currency="SGD",
        base_rate=Decimal("1.35"),
        stress_rate=to_decimal(params.fx_stress_rate),
    )
    return {"forecast": fc, "optimization": opt, "verification": ver, "fx_stress": fx}


@router.post("/scenarios/run")
def run_scenario(
    body: ScenarioRunRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    baseline_params = ScenarioRunRequest(
        name="Baseline",
        entity_code=body.entity_code,
        horizon_days=body.horizon_days,
        duration_days=body.duration_days,
        fx_stress_rate=1.35,
    )
    baseline = _evaluate_scenario(db, baseline_params)
    modified = _evaluate_scenario(db, body)

    cost_diff = round(modified["optimization"]["total_cost_usd"] - baseline["optimization"]["total_cost_usd"], 2)
    liq_diff = round(modified["forecast"]["min_projected_balance_usd"] - baseline["forecast"]["min_projected_balance_usd"], 2)
    req_diff = round(modified["forecast"]["required_funding_usd"] - baseline["forecast"]["required_funding_usd"], 2)

    risk_level = "low"
    if modified["optimization"]["feasibility_status"].startswith("infeasible"):
        risk_level = "critical"
    elif modified["forecast"]["min_projected_balance_usd"] < 0 or cost_diff > 1000:
        risk_level = "high"
    elif req_diff > 0 or cost_diff > 0:
        risk_level = "medium"

    explanation = (
        f"Compared to baseline, funding requirement changed by {req_diff:+,.2f} USD "
        f"(total cost {cost_diff:+,.2f} USD: USD {baseline['optimization']['total_cost_usd']:,.2f} → USD {modified['optimization']['total_cost_usd']:,.2f}). "
        f"FX impact at USD/SGD {body.fx_stress_rate}: {modified['fx_stress']['absolute_difference']:+,.2f} SGD ({modified['fx_stress']['percentage_difference']:+.2f}%)."
    )

    scenario_id = None
    if body.save:
        org = db.query(Organization).first()
        ent = db.query(LegalEntity).filter_by(code=body.entity_code.upper()).first()
        scn = Scenario(
            organization_id=org.id,
            entity_id=ent.id,
            name=body.name,
            description=body.description,
            is_baseline=False,
            parameters_json=body.model_dump(),
            created_by=user.email,
        )
        db.add(scn)
        db.flush()
        scenario_id = scn.id
        db.add(
            ScenarioResult(
                scenario_id=scn.id,
                required_funding_usd=round_money(modified["forecast"]["required_funding_usd"]),
                min_projected_balance_usd=round_money(modified["forecast"]["min_projected_balance_usd"]),
                total_funding_cost_usd=round_money(modified["optimization"]["total_cost_usd"]),
                alternative_cost_usd=round_money(modified["optimization"]["alternative_bank_only_cost_usd"]),
                cost_diff_vs_baseline_usd=round_money(cost_diff),
                liquidity_diff_vs_baseline_usd=round_money(liq_diff),
                risk_level=risk_level,
                feasibility_status=modified["optimization"]["feasibility_status"],
                result_json={"baseline": baseline["optimization"], "modified": modified["optimization"], "fx": modified["fx_stress"]},
                explanation=explanation,
            )
        )
        db.commit()
        record_audit(
            db=db,
            actor=user.email,
            actor_role=user.role,
            event_type="scenario_saved",
            resource_type="scenario",
            resource_id=scn.id,
            new_state={"name": body.name, "cost_diff_usd": cost_diff, "risk_level": risk_level},
            details=explanation,
        )

    return {
        "scenario_id": scenario_id,
        "name": body.name,
        "baseline": baseline,
        "modified": modified,
        "comparison": {
            "required_funding_diff_usd": req_diff,
            "cost_diff_vs_baseline_usd": cost_diff,
            "liquidity_diff_vs_baseline_usd": liq_diff,
            "risk_level": risk_level,
            "explanation": explanation,
        },
    }


@router.get("/scenarios")
def list_scenarios(db: Session = Depends(get_db)):
    rows = db.query(Scenario).order_by(Scenario.created_at.desc()).all()
    out = []
    for s in rows:
        latest_res = db.query(ScenarioResult).filter_by(scenario_id=s.id).order_by(ScenarioResult.computed_at.desc()).first()
        out.append({
            "id": s.id,
            "name": s.name,
            "description": s.description,
            "parameters": s.parameters_json,
            "created_by": s.created_by,
            "created_at": s.created_at.isoformat(),
            "latest_result": {
                "required_funding_usd": d_to_float(latest_res.required_funding_usd),
                "total_funding_cost_usd": d_to_float(latest_res.total_funding_cost_usd),
                "cost_diff_vs_baseline_usd": d_to_float(latest_res.cost_diff_vs_baseline_usd),
                "risk_level": latest_res.risk_level,
                "feasibility_status": latest_res.feasibility_status,
                "explanation": latest_res.explanation,
            } if latest_res else None,
        })
    return out


# ---- Compliance & Policy Intelligence ----

@router.get("/compliance/policies")
def list_policies(db: Session = Depends(get_db)):
    policies = db.query(TreasuryPolicy).order_by(TreasuryPolicy.code.asc()).all()
    reg_docs = db.query(RegulatoryDocument).all()
    return {
        "internal_policies": [
            {
                "id": p.id,
                "code": p.code,
                "name": p.name,
                "category": p.category,
                "rule_key": p.rule_key,
                "threshold_value": float(p.threshold_value) if p.threshold_value is not None else None,
                "threshold_unit": p.threshold_unit,
                "approval_level": p.approval_level,
                "summary": p.summary,
                "policy_text": p.policy_text,
                "version": p.version,
                "effective_date": p.effective_date.isoformat(),
                "is_internal_policy": p.is_internal_policy,
                "is_synthetic": p.is_synthetic,
            }
            for p in policies
        ],
        "regulatory_placeholders": [
            {
                "id": r.id,
                "jurisdiction": r.jurisdiction,
                "title": r.title,
                "authority": r.authority,
                "doc_status": r.doc_status,
                "summary": r.summary,
                "is_authoritative": r.is_authoritative,
            }
            for r in reg_docs
        ],
        "disclaimer": "All active policies shown are synthetic INTERNAL corporate treasury policies. External regulatory documents (IFSCA/RBI) are architectural placeholder slots only — not fabricated citations.",
    }


@router.get("/compliance/search")
def search_policies(q: str = Query(default="intercompany"), db: Session = Depends(get_db)):
    return {"query": q, "results": search_internal_policies(db, q, limit=6)}


# ---- Human Approvals Workflow ----

class SubmitApprovalRequest(BaseModel):
    funding_plan_id: Optional[str] = None
    investigation_id: Optional[str] = None
    title: Optional[str] = None
    comments: Optional[str] = None


class ApprovalDecisionRequest(BaseModel):
    comments: str = ""


@router.get("/approvals")
def list_approvals(status: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(Approval)
    if status:
        q = q.filter(Approval.status == status)
    rows = q.order_by(Approval.requested_at.desc()).all()
    ec_map = {e.id: e.code for e in db.query(LegalEntity).all()}
    return [
        {
            "id": a.id,
            "investigation_id": a.investigation_id,
            "funding_plan_id": a.funding_plan_id,
            "entity_code": ec_map.get(a.entity_id, ""),
            "title": a.title,
            "proposed_action": a.proposed_action,
            "financial_rationale": a.financial_rationale,
            "estimated_cost_usd": d_to_float(a.estimated_cost_usd),
            "required_funding_usd": d_to_float(a.required_funding_usd),
            "risk_assessment": a.risk_assessment,
            "compliance_status": a.compliance_status,
            "verification_status": a.verification_status,
            "required_approval_level": a.required_approval_level,
            "status": a.status,
            "allocation_summary": a.allocation_summary_json or [],
            "evidence": a.evidence_json or {},
            "requested_by": a.requested_by,
            "reviewed_by": a.reviewed_by,
            "reviewer_comments": a.reviewer_comments,
            "requested_at": a.requested_at.isoformat(),
            "decided_at": a.decided_at.isoformat() if a.decided_at else None,
        }
        for a in rows
    ]


@router.post("/approvals")
def submit_approval(
    body: SubmitApprovalRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    org = db.query(Organization).first()
    fp = None
    if body.funding_plan_id:
        fp = db.query(FundingPlan).filter_by(id=body.funding_plan_id).first()
    if not fp and body.investigation_id:
        fp = db.query(FundingPlan).filter_by(investigation_id=body.investigation_id).order_by(FundingPlan.created_at.desc()).first()
    if not fp:
        fp = db.query(FundingPlan).order_by(FundingPlan.created_at.desc()).first()
    if not fp:
        raise HTTPException(status_code=400, detail="No funding plan available to submit. Run Funding Optimization or AI Investigation first.")

    allocs = [
        {
            "source_code": a.source_code,
            "source_name": a.source_name,
            "allocated_amount_usd": d_to_float(a.allocated_amount_usd),
            "total_cost_usd": d_to_float(a.total_cost_usd),
        }
        for a in fp.allocations
    ]
    ent = db.query(LegalEntity).filter_by(id=fp.entity_id).first()
    ap = Approval(
        organization_id=org.id,
        investigation_id=body.investigation_id or fp.investigation_id,
        funding_plan_id=fp.id,
        entity_id=fp.entity_id,
        title=body.title or f"Approve {ent.code if ent else ''} USD {d_to_float(fp.required_amount_usd):,.0f} Optimal Funding Plan",
        proposed_action=fp.explanation or "Proposed intercompany & bank funding allocation (simulation only — zero live fund movement).",
        financial_rationale=f"Saves USD {d_to_float(fp.savings_usd):,.2f} vs bank-only alternative (total cost USD {d_to_float(fp.total_cost_usd):,.2f}).",
        estimated_cost_usd=fp.total_cost_usd,
        required_funding_usd=fp.required_amount_usd,
        risk_assessment="Requires human review per POL-APR-004 (threshold USD 1.0M). No automated transfers executed.",
        compliance_status="review_required",
        verification_status="verified" if fp.verification_passed else "pending",
        required_approval_level="approver" if to_decimal(fp.required_amount_usd) > Decimal("1000000") else "treasury_manager",
        status="pending",
        allocation_summary_json=allocs,
        evidence_json={"funding_plan_id": fp.id, "investigation_id": fp.investigation_id, "user_note": body.comments},
        requested_by=user.email,
    )
    db.add(ap)
    db.commit()
    db.refresh(ap)
    record_audit(
        db=db,
        actor=user.email,
        actor_role=user.role,
        event_type="approval_submitted",
        resource_type="approval",
        resource_id=ap.id,
        investigation_id=ap.investigation_id,
        new_state={"status": "pending", "required_funding_usd": d_to_float(ap.required_funding_usd)},
        details=f"Submitted funding plan {fp.id} for human approval.",
    )
    return {"id": ap.id, "status": ap.status, "title": ap.title, "funding_plan_id": fp.id}


@router.post("/approvals/{approval_id}/approve")
def approve_request(
    approval_id: str,
    body: ApprovalDecisionRequest,
    user: User = Depends(require_permission("approve")),
    db: Session = Depends(get_db),
):
    ap = db.query(Approval).filter_by(id=approval_id).first()
    if not ap:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if ap.status != "pending":
        raise HTTPException(status_code=400, detail=f"Approval is already '{ap.status}'.")
    # Strict governance rules (Part 3):
    # 1. Nobody may approve their own request.
    if ap.requested_by and ap.requested_by.lower() == user.email.lower():
        raise HTTPException(
            status_code=403,
            detail="Self-approval is not permitted. A different authorized approver must review this request.",
        )
    # 2. Funding plans above USD 1,000,000 may ONLY be approved by the 'approver' role (not administrator).
    if d_to_float(ap.required_funding_usd) > 1_000_000 and user.role.lower() != "approver":
        raise HTTPException(
            status_code=403,
            detail="Funding plans above USD 1,000,000 can only be approved by the 'approver' role (administrators cannot approve).",
        )
    prev = {"status": ap.status}
    ap.status = "approved"
    ap.reviewed_by = user.email
    ap.reviewer_comments = body.comments
    ap.decided_at = datetime.now(timezone.utc)
    db.commit()
    record_audit(
        db=db,
        actor=user.email,
        actor_role=user.role,
        event_type="approval_approved",
        resource_type="approval",
        resource_id=ap.id,
        investigation_id=ap.investigation_id,
        previous_state=prev,
        new_state={"status": "approved", "comments": body.comments},
        details=f"Approved funding proposal (simulation only — NO real funds moved): {ap.title}",
        calculation_snapshot={"required_funding_usd": d_to_float(ap.required_funding_usd), "estimated_cost_usd": d_to_float(ap.estimated_cost_usd)},
    )
    return {"id": ap.id, "status": ap.status, "reviewed_by": ap.reviewed_by, "decided_at": ap.decided_at.isoformat()}


@router.post("/approvals/{approval_id}/reject")
def reject_request(
    approval_id: str,
    body: ApprovalDecisionRequest,
    user: User = Depends(require_permission("reject")),
    db: Session = Depends(get_db),
):
    ap = db.query(Approval).filter_by(id=approval_id).first()
    if not ap:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    if ap.status != "pending":
        raise HTTPException(status_code=400, detail=f"Approval is already '{ap.status}'.")
    # Strict governance rules (Part 3):
    # 1. Nobody may approve their own request.
    if ap.requested_by and ap.requested_by.lower() == user.email.lower():
        raise HTTPException(
            status_code=403,
            detail="Self-approval is not permitted. A different authorized approver must review this request.",
        )
    # 2. Funding plans above USD 1,000,000 may ONLY be approved by the 'approver' role (not administrator).
    if d_to_float(ap.required_funding_usd) > 1_000_000 and user.role.lower() != "approver":
        raise HTTPException(
            status_code=403,
            detail="Funding plans above USD 1,000,000 can only be approved by the 'approver' role (administrators cannot approve).",
        )
    prev = {"status": ap.status}
    ap.status = "rejected"
    ap.reviewed_by = user.email
    ap.reviewer_comments = body.comments
    ap.decided_at = datetime.now(timezone.utc)
    db.commit()
    record_audit(
        db=db,
        actor=user.email,
        actor_role=user.role,
        event_type="approval_rejected",
        resource_type="approval",
        resource_id=ap.id,
        investigation_id=ap.investigation_id,
        previous_state=prev,
        new_state={"status": "rejected", "comments": body.comments},
        details=f"Rejected funding proposal: {ap.title}",
    )
    return {"id": ap.id, "status": ap.status, "reviewed_by": ap.reviewed_by, "decided_at": ap.decided_at.isoformat()}


# ---- Immutable-Style Audit Trail ----

@router.get("/audit")
def list_audit_logs(
    event_type: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if event_type:
        q = q.filter(AuditLog.event_type == event_type)
    rows = q.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": a.id,
            "actor": a.actor,
            "actor_role": a.actor_role,
            "event_type": a.event_type,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "investigation_id": a.investigation_id,
            "previous_state": a.previous_state,
            "new_state": a.new_state,
            "details": a.details,
            "calculation_snapshot": a.calculation_snapshot,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


# ---- Reports & CSV Export ----

@router.get("/reports/summary")
def generate_report_summary(report_type: str = Query(default="global_treasury"), db: Session = Depends(get_db)):
    summary = compute_global_treasury_summary(db, horizon_days=30)
    latest_plan = db.query(FundingPlan).order_by(FundingPlan.created_at.desc()).first()
    approvals = db.query(Approval).order_by(Approval.requested_at.desc()).limit(10).all()
    invs = db.query(Investigation).order_by(Investigation.started_at.desc()).limit(5).all()
    return {
        "report_type": report_type,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "is_synthetic": True,
        "disclaimer": "Generated from synthetic demonstration data using deterministic Python calculations.",
        "global_summary": summary,
        "latest_funding_plan": {
            "id": latest_plan.id,
            "plan_name": latest_plan.plan_name,
            "required_amount_usd": d_to_float(latest_plan.required_amount_usd),
            "total_cost_usd": d_to_float(latest_plan.total_cost_usd),
            "alternative_cost_usd": d_to_float(latest_plan.alternative_cost_usd),
            "savings_usd": d_to_float(latest_plan.savings_usd),
            "solver_status": latest_plan.solver_status,
            "explanation": latest_plan.explanation,
        } if latest_plan else None,
        "recent_approvals": [
            {"id": a.id, "title": a.title, "status": a.status, "required_funding_usd": d_to_float(a.required_funding_usd), "reviewed_by": a.reviewed_by}
            for a in approvals
        ],
        "recent_investigations": [
            {"id": i.id, "title": i.title, "status": i.status, "verification_status": i.verification_status, "summary": i.summary}
            for i in invs
        ],
    }


@router.get("/reports/export.csv")
def export_report_csv(report_type: str = Query(default="global_treasury"), db: Session = Depends(get_db)):
    summary = compute_global_treasury_summary(db, horizon_days=30)
    lines = []
    if report_type == "approvals":
        lines.append("Approval ID,Title,Status,Required Funding USD,Estimated Cost USD,Requested By,Reviewed By,Decided At")
        for a in db.query(Approval).order_by(Approval.requested_at.desc()).all():
            title = a.title.replace('"', '""')
            lines.append(f'{a.id},"{title}",{a.status},{d_to_float(a.required_funding_usd)},{d_to_float(a.estimated_cost_usd)},{a.requested_by},{a.reviewed_by or ""},{a.decided_at.isoformat() if a.decided_at else ""}')
    elif report_type == "funding":
        lines.append("Plan ID,Plan Name,Required USD,Allocated USD,Duration Days,Total Cost USD,Bank-Only Cost USD,Savings USD,Solver Status,Verified")
        for p in db.query(FundingPlan).order_by(FundingPlan.created_at.desc()).all():
            name = p.plan_name.replace('"', '""')
            lines.append(f'{p.id},"{name}",{d_to_float(p.required_amount_usd)},{d_to_float(p.allocated_amount_usd)},{p.duration_days},{d_to_float(p.total_cost_usd)},{d_to_float(p.alternative_cost_usd)},{d_to_float(p.savings_usd)},{p.solver_status},{p.verification_passed}')
    else:
        lines.append("Entity Code,Entity Name,Country,Currency,Opening Cash USD,30d Obligations USD,Min Reserve USD,Min Projected Balance USD,First Breach Day,Funding Required USD,Surplus USD,Risk Status")
        for e in summary["cash_by_entity"]:
            name = e["name"].replace('"', '""')
            lines.append(f'{e["code"]},"{name}",{e["country_code"]},{e["currency"]},{e["cash_usd"]},{e["obligations_usd"]},{e["min_reserve_usd"]},{e["min_projected_balance_usd"]},{e["first_breach_day"] if e["first_breach_day"] is not None else ""},{e["required_funding_usd"]},{e["surplus_usd"]},{e["risk_status"]}')

    csv_content = "\n".join(lines)
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="trezora_{report_type}_report.csv"'},
    )
