"""Genuine LangGraph Multi-Agent Orchestrator for TREZORA AI.

Executes a structured, stateful graph of 9 specialist treasury agents:
  Treasury Manager -> [Cash Flow, Liquidity, FX Risk] -> Funding -> Optimization
  -> Compliance -> Verification (with bounded retry loop <= 3) -> Reporting

Every agent step records a real AgentRun and every tool execution records a real
AgentToolLog in the database. Events are yielded in real time for SSE streaming.
If Ollama (Qwen3.5 4B / 2B) is online, qualitative reasoning summaries are enriched
by the LLM while keeping ALL financial calculations strictly deterministic in Python.
If Ollama is offline, the orchestrator transparently runs in `deterministic_fallback` mode.
"""
from datetime import datetime, timezone
from decimal import Decimal
import re
from typing import Any, Callable, Dict, Generator, List, Optional, TypedDict
from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from app.agents.llm_provider import generate_llm_explanation, probe_ollama_status
from app.audit.audit_service import record_audit
from app.core.money import round_money
from app.models.entities import (
    AgentRun,
    Approval,
    FundingAllocation,
    FundingPlan,
    Investigation,
    LegalEntity,
    Organization,
)
from app.schemas.agents import InvestigationPlan
from app.tools.treasury_tools import (
    execute_logged_tool,
    tool_check_compliance,
    tool_evaluate_liquidity,
    tool_fx_stress_test,
    tool_get_cash_flow_records,
    tool_list_funding_sources,
    tool_run_funding_optimizer,
    tool_verify_plan,
)

MAX_RETRIES = 3


class TreasuryGraphState(TypedDict, total=False):
    investigation_id: str
    user_query: str
    entity_code: str
    horizon_days: int
    duration_days: int
    fx_stress_rate: float
    custom_source_limits: Optional[Dict[str, float]]
    auto_submit_approval: bool
    triggered_by: str
    execution_mode: str
    llm_model: Optional[str]
    plan: Dict[str, Any]
    cash_flow_result: Dict[str, Any]
    liquidity_result: Dict[str, Any]
    fx_result: Dict[str, Any]
    funding_sources_result: Dict[str, Any]
    optimization_result: Dict[str, Any]
    compliance_result: Dict[str, Any]
    verification_result: Dict[str, Any]
    funding_plan_id: Optional[str]
    approval_id: Optional[str]
    retry_count: int
    final_summary: str
    agent_summaries: List[Dict[str, Any]]
    error: Optional[str]


def _extract_entity_code(query: str, fallback: Optional[str]) -> str:
    if fallback and fallback.upper() in ("US", "SG", "UK", "EU", "IN", "AE"):
        return fallback.upper()
    q = query.upper()
    for code, words in [
        ("US", ["US ", "UNITED STATES", "AMERICA", "U.S."]),
        ("SG", ["SG ", "SINGAPORE", "APAC"]),
        ("UK", ["UK ", "BRITAIN", "UNITED KINGDOM", "GBP"]),
        ("EU", ["EU ", "EUROPE", "GERMANY", "EUR"]),
        ("IN", ["IN ", "INDIA", "GIFT", "IFSC", "INR"]),
        ("AE", ["AE ", "UAE", "MENA", "DUBAI", "AED"]),
    ]:
        if any(w in q for w in words):
            return code
    return "US"


def run_multi_agent_investigation(
    db: Session,
    user_query: str,
    entity_code: Optional[str] = "US",
    horizon_days: int = 30,
    duration_days: int = 30,
    fx_stress_rate: Optional[float] = 1.46,
    custom_source_limits: Optional[Dict[str, float]] = None,
    auto_submit_approval: bool = False,
    triggered_by: str = "demo_user",
    event_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
) -> Dict[str, Any]:
    """Execute the full LangGraph multi-agent investigation synchronously and emit events."""
    org = db.query(Organization).first()
    if not org:
        raise RuntimeError("Database is not initialized with an organization.")

    resolved_entity_code = _extract_entity_code(user_query, entity_code)
    entity = db.query(LegalEntity).filter_by(code=resolved_entity_code).first()
    llm_status = probe_ollama_status(timeout_s=0.8)

    investigation = Investigation(
        organization_id=org.id,
        entity_id=entity.id if entity else None,
        title=f"{resolved_entity_code} Liquidity & Funding Investigation",
        user_query=user_query,
        status="running",
        execution_mode=llm_status.mode,
        llm_model=llm_status.model,
        retry_count=0,
        triggered_by=triggered_by,
    )
    db.add(investigation)
    db.commit()
    db.refresh(investigation)

    def emit(event_type: str, payload: Dict[str, Any]) -> None:
        if event_callback:
            event_callback({"event": event_type, "investigation_id": investigation.id, "timestamp": datetime.now(timezone.utc).isoformat(), **payload})

    emit("investigation_started", {
        "title": investigation.title,
        "execution_mode": llm_status.mode,
        "llm_model": llm_status.model,
        "llm_detail": llm_status.detail,
        "entity_code": resolved_entity_code,
    })

    def start_agent_run(agent_name: str, attempt: int = 1) -> AgentRun:
        ar = AgentRun(
            investigation_id=investigation.id,
            agent_name=agent_name,
            status="running",
            attempt=attempt,
        )
        db.add(ar)
        db.commit()
        db.refresh(ar)
        emit("agent_started", {"agent_name": agent_name, "agent_run_id": ar.id, "attempt": attempt})
        return ar

    def finish_agent_run(
        ar: AgentRun,
        status: str,
        reasoning: str,
        output: Dict[str, Any],
        evidence_refs: List[str],
        error_msg: Optional[str] = None,
    ) -> Dict[str, Any]:
        ar.status = status
        ar.reasoning_summary = reasoning
        ar.structured_output = output
        ar.evidence_refs = evidence_refs
        ar.error_message = error_msg
        ar.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(ar)
        emit("agent_completed", {
            "agent_name": ar.agent_name,
            "agent_run_id": ar.id,
            "status": status,
            "attempt": ar.attempt,
            "reasoning_summary": reasoning,
            "evidence_refs": evidence_refs,
            "error_message": error_msg,
        })
        return {"agent_name": ar.agent_name, "status": status, "reasoning_summary": reasoning, "evidence_refs": evidence_refs}

    def run_tool(ar: AgentRun, tool_name: str, tool_input: Dict[str, Any], fn: Callable[[], Dict[str, Any]]) -> Dict[str, Any]:
        emit("tool_started", {"agent_name": ar.agent_name, "tool_name": tool_name, "tool_input": tool_input})
        out, log = execute_logged_tool(db, investigation.id, ar.id, tool_name, tool_input, fn)
        emit("tool_completed", {
            "agent_name": ar.agent_name,
            "tool_name": tool_name,
            "status": log.status,
            "duration_ms": log.duration_ms,
            "error_message": log.error_message,
        })
        return out

    # ---- LangGraph Node Implementations ----

    def treasury_manager_node(state: TreasuryGraphState) -> Dict[str, Any]:
        ar = start_agent_run("Treasury Manager Agent", attempt=1)
        plan = InvestigationPlan(
            objective=f"Diagnose {state['entity_code']} liquidity over {state['horizon_days']}d, optimize minimum-cost funding, stress-test USD/SGD FX risk, verify policies, and independently validate calculations.",
            target_entity_code=state["entity_code"],
            horizon_days=state["horizon_days"],
            duration_days=state["duration_days"],
            fx_stress_pair="USD/SGD",
            fx_stress_rate=state.get("fx_stress_rate") or 1.46,
            planned_agents=[
                "Cash Flow Agent",
                "Liquidity Agent",
                "FX Risk Agent",
                "Funding Agent",
                "Optimization Agent",
                "Compliance Agent",
                "Verification Agent",
                "Reporting Agent",
            ],
            rationale="Sequential multi-agent orchestration separating discovery, deterministic calculation, optimization, policy checks, and independent verification.",
        )
        plan_dict = plan.model_dump()
        investigation.plan_json = plan_dict
        db.commit()

        reasoning = f"Created structured investigation plan for {plan.target_entity_code} ({plan.horizon_days}-day horizon, {plan.duration_days}-day funding term). Dispatching Cash Flow, Liquidity, and FX Risk specialist agents."
        if state["execution_mode"] in ("ollama_llm", "gemini_llm"):
            llm_note = generate_llm_explanation(
                f"You are a corporate Treasury Manager AI. In 2 concise sentences, state why investigating this query requires inspecting cash flows, global surplus, FX exposure, and policy compliance. Query: {state['user_query']}",
                model=state.get("llm_model"),
            )
            if llm_note:
                reasoning = f"{reasoning} [LLM Note: {llm_note}]"

        summary = finish_agent_run(ar, "completed", reasoning, plan_dict, ["investigation_plan", f"entity:{plan.target_entity_code}"])
        return {"plan": plan_dict, "agent_summaries": [*state.get("agent_summaries", []), summary]}

    def cash_flow_node(state: TreasuryGraphState) -> Dict[str, Any]:
        ar = start_agent_run("Cash Flow Agent", attempt=1)
        out = run_tool(
            ar,
            "get_cash_flow_records",
            {"entity_code": state["entity_code"], "horizon_days": state["horizon_days"]},
            lambda: tool_get_cash_flow_records(db, state["entity_code"], state["horizon_days"]),
        )
        if "error" in out:
            s = finish_agent_run(ar, "failed", out["error"], out, [], error_msg=out["error"])
            return {"cash_flow_result": out, "error": out["error"], "agent_summaries": [*state["agent_summaries"], s]}

        top_out = ", ".join(
            f"Day {o['day']} {o['category']} (-USD {abs(o['amount_usd']):,.0f})"
            for o in out["major_outflows"][:4]
        )
        reasoning = (
            f"Examined {out['scheduled_flows_count']} scheduled cash flows and {out['historical_sample_count']} recent historical transactions for {out['entity_name']}. "
            f"Total outflows: USD {out['total_scheduled_outflows_usd']:,.2f}; inflows: USD {out['total_scheduled_inflows_usd']:,.2f}. Key outflows: {top_out or 'None'}."
        )
        s = finish_agent_run(ar, "completed", reasoning, out, [f"cash_flows:{state['entity_code']}", f"txns:{state['entity_code']}"])
        return {"cash_flow_result": out, "agent_summaries": [*state["agent_summaries"], s]}

    def liquidity_node(state: TreasuryGraphState) -> Dict[str, Any]:
        ar = start_agent_run("Liquidity Agent", attempt=1)
        out = run_tool(
            ar,
            "evaluate_entity_liquidity",
            {"entity_code": state["entity_code"], "horizon_days": state["horizon_days"]},
            lambda: tool_evaluate_liquidity(db, state["entity_code"], state["horizon_days"]),
        )
        if "error" in out:
            s = finish_agent_run(ar, "failed", out["error"], out, [], error_msg=out["error"])
            return {"liquidity_result": out, "error": out["error"], "agent_summaries": [*state["agent_summaries"], s]}

        fc = out["entity_forecast"]
        surp_desc = ", ".join(f"{e['code']} (+USD {e['surplus_usd']:,.0f})" for e in out["surplus_entities"][:3])
        if fc["required_funding_usd"] > 0:
            reasoning = (
                f"Global group cash is USD {out['group_global_cash_usd']:,.0f} vs obligations USD {out['group_total_obligations_usd']:,.0f} "
                f"(net surplus USD {out['group_net_position_usd']:,.0f}). However, {fc['entity_code']} breaches its USD {fc['min_reserve_usd']:,.0f} reserve "
                f"on Day {fc['first_breach_day']} (shortfall USD {fc['first_breach_shortfall_usd']:,.0f}) and reaches USD {fc['min_projected_balance_usd']:,.0f} on Day {fc['min_balance_day']}, "
                f"requiring USD {fc['required_funding_usd']:,.0f} total funding. Surplus entities detected: {surp_desc}."
            )
        else:
            reasoning = f"{fc['entity_code']} maintains minimum balance USD {fc['min_projected_balance_usd']:,.0f} above reserve USD {fc['min_reserve_usd']:,.0f}. Surplus peers: {surp_desc}."
        s = finish_agent_run(ar, "completed", reasoning, {k: v for k, v in out.items() if k != "entity_forecast"} | {"summary_forecast": {k: v for k, v in fc.items() if k != "timeline"}}, [f"forecast:{fc['entity_code']}", "global_treasury_summary"])
        return {"liquidity_result": out, "agent_summaries": [*state["agent_summaries"], s]}

    def fx_risk_node(state: TreasuryGraphState) -> Dict[str, Any]:
        ar = start_agent_run("FX Risk Agent", attempt=1)
        stress_r = state.get("fx_stress_rate") or 1.46
        out = run_tool(
            ar,
            "run_fx_stress_test",
            {"base_currency": "USD", "quote_currency": "SGD", "amount": 3500000.0, "stress_rate": stress_r},
            lambda: tool_fx_stress_test(db, "USD", "SGD", amount=3500000.0, stress_rate=stress_r),
        )
        if "error" in out:
            s = finish_agent_run(ar, "failed", out["error"], out, [], error_msg=out["error"])
            return {"fx_result": out, "agent_summaries": [*state["agent_summaries"], s]}

        reasoning = (
            f"Stress-tested USD {out['exposure_amount']:,.0f} synthetic FX exposure at USD/SGD base {out['base_rate']} → stress {out['stress_rate']}: "
            f"SGD {out['base_value']:,.0f} → SGD {out['stress_value']:,.0f} "
            f"({out['absolute_difference']:+,.0f} SGD, {out['percentage_difference']:+.2f}%). Illustrative synthetic rates only."
        )
        s = finish_agent_run(ar, "completed", reasoning, out, ["fx_quote:USD/SGD", "fx_exposure:US_SG"])
        return {"fx_result": out, "agent_summaries": [*state["agent_summaries"], s]}

    def funding_node(state: TreasuryGraphState) -> Dict[str, Any]:
        ar = start_agent_run("Funding Agent", attempt=1)
        out = run_tool(
            ar,
            "list_available_funding_sources",
            {"custom_source_limits": state.get("custom_source_limits") or {}},
            lambda: tool_list_funding_sources(db, custom_source_limits=state.get("custom_source_limits")),
        )
        parts = [
            f"{s['name']} (cap USD {s['max_available_usd']:,.0f}, {s['annual_interest_rate']*100:.2f}% APR, {s['variable_fee_rate']*100:.2f}% fee)"
            for s in out["sources"]
        ]
        reasoning = f"Evaluated {out['count']} active funding sources for potential allocation: " + "; ".join(parts) + "."
        s = finish_agent_run(ar, "completed", reasoning, out, ["funding_sources"])
        return {"funding_sources_result": out, "agent_summaries": [*state["agent_summaries"], s]}

    def optimization_node(state: TreasuryGraphState) -> Dict[str, Any]:
        attempt = state.get("retry_count", 0) + 1
        ar = start_agent_run("Optimization Agent", attempt=attempt)
        fc = state["liquidity_result"]["entity_forecast"]
        req_amt = fc["required_funding_usd"]
        out = run_tool(
            ar,
            "optimize_funding_ortools",
            {
                "required_amount_usd": req_amt,
                "duration_days": state["duration_days"],
                "entity_code": state["entity_code"],
                "custom_source_limits": state.get("custom_source_limits") or {},
            },
            lambda: tool_run_funding_optimizer(
                db,
                required_amount_usd=req_amt,
                duration_days=state["duration_days"],
                entity_code=state["entity_code"],
                custom_source_limits=state.get("custom_source_limits"),
            ),
        )
        status = "completed" if out["solver_status"] in ("OPTIMAL", "FEASIBLE") else "failed"
        s = finish_agent_run(ar, status, out["explanation"], out, ["ortools_cbc_solver", "funding_cost_decimal_model"], error_msg=None if status == "completed" else out["explanation"])
        return {"optimization_result": out, "agent_summaries": [*state["agent_summaries"], s]}

    def compliance_node(state: TreasuryGraphState) -> Dict[str, Any]:
        attempt = state.get("retry_count", 0) + 1
        ar = start_agent_run("Compliance Agent", attempt=attempt)
        opt = state["optimization_result"]
        fc = state["liquidity_result"]["entity_forecast"]
        out = run_tool(
            ar,
            "evaluate_internal_policies",
            {
                "required_amount_usd": opt["required_amount_usd"],
                "entity_code": state["entity_code"],
                "allocations_count": len(opt["allocations"]),
            },
            lambda: tool_check_compliance(
                db,
                required_amount_usd=opt["required_amount_usd"],
                allocations=opt["allocations"],
                entity_code=state["entity_code"],
                min_projected_balance_before_usd=fc["min_projected_balance_usd"],
            ),
        )
        reasoning = (
            f"Checked {len(out['checks'])} synthetic internal corporate treasury policies. "
            f"Overall status: {out['overall_status'].upper()}; required approval level: {out['required_approval_level']}. "
            f"External regulatory citations are intentionally excluded."
        )
        s = finish_agent_run(ar, "completed", reasoning, out, [c["policy_code"] for c in out["checks"]])
        return {"compliance_result": out, "agent_summaries": [*state["agent_summaries"], s]}

    def verification_node(state: TreasuryGraphState) -> Dict[str, Any]:
        attempt = state.get("retry_count", 0) + 1
        ar = start_agent_run("Verification Agent", attempt=attempt)
        opt = state["optimization_result"]
        fc = state["liquidity_result"]["entity_forecast"]
        if opt["solver_status"] not in ("OPTIMAL", "FEASIBLE"):
            out = {
                "verified": False,
                "status": "rejected",
                "issues": [f"Optimizer returned non-feasible status: {opt['solver_status']}"],
                "checks": [],
                "summary": f"Verification rejected plan because solver status is {opt['solver_status']}.",
            }
            s = finish_agent_run(ar, "failed", out["summary"], out, ["independent_verifier"], error_msg=out["summary"])
            return {"verification_result": out, "retry_count": attempt, "agent_summaries": [*state["agent_summaries"], s]}

        out = run_tool(
            ar,
            "independent_verify_funding_plan",
            {
                "required_amount_usd": opt["required_amount_usd"],
                "reported_total_cost_usd": opt["total_cost_usd"],
                "duration_days": state["duration_days"],
                "entity_code": state["entity_code"],
            },
            lambda: tool_verify_plan(
                db,
                required_amount_usd=opt["required_amount_usd"],
                allocations=opt["allocations"],
                reported_total_cost_usd=opt["total_cost_usd"],
                duration_days=state["duration_days"],
                min_projected_balance_before_usd=fc["min_projected_balance_usd"],
                entity_code=state["entity_code"],
                custom_source_limits=state.get("custom_source_limits"),
            ),
        )
        status = "completed" if out["verified"] else "failed"
        s = finish_agent_run(ar, status, out["summary"], out, ["decimal_cost_recalc", "reserve_restoration_check"], error_msg=None if out["verified"] else out["summary"])
        return {"verification_result": out, "retry_count": attempt, "agent_summaries": [*state["agent_summaries"], s]}

    def after_verification(state: TreasuryGraphState) -> str:
        ver = state.get("verification_result", {})
        if ver.get("verified"):
            return "reporting"
        if state.get("retry_count", 0) < MAX_RETRIES and state.get("optimization_result", {}).get("solver_status") in ("OPTIMAL", "FEASIBLE"):
            return "optimization"
        return "reporting"

    def reporting_node(state: TreasuryGraphState) -> Dict[str, Any]:
        ar = start_agent_run("Reporting Agent", attempt=1)
        opt = state.get("optimization_result", {})
        comp = state.get("compliance_result", {})
        ver = state.get("verification_result", {})
        fc = state.get("liquidity_result", {}).get("entity_forecast", {})
        fx = state.get("fx_result", {})

        # Persist authoritative FundingPlan in DB
        ent = db.query(LegalEntity).filter_by(code=state["entity_code"]).first()
        fplan_id: Optional[str] = None
        approval_id: Optional[str] = None
        if ent and opt and opt.get("required_amount_usd", 0) >= 0:
            fp = FundingPlan(
                investigation_id=investigation.id,
                entity_id=ent.id,
                plan_name=f"{state['entity_code']} {state['duration_days']}-Day Optimal Funding Plan ({investigation.id[-6:]})",
                required_amount_usd=round_money(opt.get("required_amount_usd", 0)),
                allocated_amount_usd=round_money(opt.get("allocated_amount_usd", 0)),
                duration_days=state["duration_days"],
                total_cost_usd=round_money(opt.get("total_cost_usd", 0)),
                alternative_cost_usd=round_money(opt.get("alternative_bank_only_cost_usd", 0)),
                savings_usd=round_money(opt.get("savings_usd", 0)),
                solver_status=opt.get("solver_status", "ERROR"),
                feasibility_status=opt.get("feasibility_status", "unknown"),
                assumptions_json=opt.get("assumptions"),
                constraints_json=opt.get("constraints"),
                explanation=opt.get("explanation"),
                verification_passed=bool(ver.get("verified")),
            )
            db.add(fp)
            db.flush()
            fplan_id = fp.id
            for a in opt.get("allocations", []):
                db.add(
                    FundingAllocation(
                        funding_plan_id=fp.id,
                        funding_source_id=a.get("funding_source_id"),
                        source_name=a["source_name"],
                        source_code=a["source_code"],
                        allocated_amount_usd=round_money(a["allocated_amount_usd"]),
                        annual_interest_rate=Decimal(str(a["annual_interest_rate"])),
                        variable_fee_rate=Decimal(str(a["variable_fee_rate"])),
                        fixed_fee_usd=round_money(a.get("fixed_fee_usd", 0)),
                        interest_cost_usd=round_money(a["interest_cost_usd"]),
                        variable_fee_cost_usd=round_money(a["variable_fee_cost_usd"]),
                        total_cost_usd=round_money(a["total_cost_usd"]),
                    )
                )
            db.commit()

            if state.get("auto_submit_approval") and ver.get("verified"):
                ap = Approval(
                    organization_id=org.id,
                    investigation_id=investigation.id,
                    funding_plan_id=fp.id,
                    entity_id=ent.id,
                    title=f"Approve {state['entity_code']} USD {opt.get('required_amount_usd', 0):,.0f} Funding Allocation",
                    proposed_action=opt.get("explanation", "Execute proposed internal funding plan after human sign-off (simulation only — no real funds move)."),
                    financial_rationale=f"Saves USD {opt.get('savings_usd', 0):,.2f} ({opt.get('savings_pct', 0):.2f}%) compared with {opt.get('alternative_label', 'bank-only funding')}.",
                    estimated_cost_usd=round_money(opt.get("total_cost_usd", 0)),
                    required_funding_usd=round_money(opt.get("required_amount_usd", 0)),
                    risk_assessment=f"FX watch: USD/SGD stress impact {fx.get('absolute_difference', 0):+,.0f} SGD ({fx.get('percentage_difference', 0):+.2f}%).",
                    compliance_status=comp.get("overall_status", "review_required"),
                    verification_status=ver.get("status", "pending"),
                    required_approval_level=comp.get("required_approval_level", "approver"),
                    status="pending",
                    allocation_summary_json=opt.get("allocations", []),
                    evidence_json={
                        "investigation_id": investigation.id,
                        "funding_plan_id": fp.id,
                        "verification_checks": ver.get("checks", []),
                        "policy_checks": comp.get("checks", []),
                    },
                    requested_by=state["triggered_by"],
                )
                db.add(ap)
                db.commit()
                db.refresh(ap)
                approval_id = ap.id

        exec_summary = (
            f"TREZORA AI completed investigation {investigation.id} for {state['entity_code']}. "
            f"Projected liquidity deficit: USD {fc.get('required_funding_usd', 0):,.2f} (reserve breach Day {fc.get('first_breach_day')}). "
            f"{opt.get('explanation', '')} "
            f"FX stress ({fx.get('base_rate')}→{fx.get('stress_rate')} USD/SGD): SGD {fx.get('base_value', 0):,.0f} → SGD {fx.get('stress_value', 0):,.0f} ({fx.get('percentage_difference', 0):+.2f}%). "
            f"Compliance: {comp.get('overall_status', 'unknown').upper()} | Verification: {ver.get('status', 'unknown').upper()}."
        )
        # Question-aware deterministic lead sentence (100% verified backend numbers)
        q_low = (state.get("user_query") or "").lower()
        lead_answer = ""
        if any(k in q_low for k in ("fx", "sgd", "currency", "exchange", "rate")):
            lead_answer = (
                f"FX Stress Impact: Moving USD/SGD from {fx.get('base_rate')} to {fx.get('stress_rate')} shifts the equivalent obligation "
                f"from SGD {fx.get('base_value', 0):,.0f} to SGD {fx.get('stress_value', 0):,.0f} "
                f"({fx.get('absolute_difference', 0):+,.0f} SGD, {fx.get('percentage_difference', 0):+.2f}%)."
            )
        elif any(k in q_low for k in ("verif", "compli", "policy", "approv", "who can")):
            passed = sum(1 for c in (ver.get("checks") or []) if c.get("passed"))
            total_c = len(ver.get("checks") or [])
            lead_answer = (
                f"Governance Status: Verification is {ver.get('status', 'unknown').upper()} ({passed}/{total_c} checks passed) "
                f"and compliance is {comp.get('overall_status', 'unknown').upper()}. "
                f"Funding above USD 1,000,000 requires sign-off by the 'approver' role (administrators and submitters cannot approve)."
            )
        elif any(k in q_low for k in ("save", "saving", "bank", "cost", "cheap", "efficien", "optim", "strategy", "singapore", "cap")):
            lead_answer = (
                f"Funding Cost Comparison: {opt.get('explanation', '')}"
            )
        elif any(k in q_low for k in ("why", "short", "deficit", "breach", "gap")):
            lead_answer = (
                f"Root Cause: {state['entity_code']} hits a reserve breach on Day {fc.get('first_breach_day')} "
                f"(lowest projected balance USD {fc.get('min_projected_balance_usd', 0):,.2f} vs minimum reserve), "
                f"creating a USD {fc.get('required_funding_usd', 0):,.2f} funding requirement despite positive group-wide surplus."
            )

        if state["execution_mode"] in ("ollama_llm", "gemini_llm"):
            llm_sum = generate_llm_explanation(
                f"You are a corporate treasury advisor. Answer the user's specific question directly in 2-4 crisp sentences using ONLY these verified backend facts (never invent or alter any number):\n\nUser Question: {state['user_query']}\n\nVerified Backend Facts: {exec_summary}",
                model=state.get("llm_model"),
            )
            if llm_sum:
                exec_summary = f"{llm_sum}\n\nVerified Figures: {exec_summary}"
            elif lead_answer:
                exec_summary = f"{lead_answer}\n\nFull Investigation: {exec_summary}"
        elif lead_answer:
            exec_summary = f"{lead_answer}\n\nFull Investigation: {exec_summary}"

        report_payload = {
            "funding_plan_id": fplan_id,
            "approval_id": approval_id,
            "required_funding_usd": opt.get("required_amount_usd", 0),
            "total_cost_usd": opt.get("total_cost_usd", 0),
            "savings_usd": opt.get("savings_usd", 0),
            "verification_status": ver.get("status"),
            "compliance_status": comp.get("overall_status"),
        }
        s = finish_agent_run(ar, "completed", exec_summary, report_payload, [f"funding_plan:{fplan_id}" if fplan_id else "no_plan"])

        investigation.status = "awaiting_approval" if approval_id else ("completed" if ver.get("verified") else "failed")
        investigation.summary = exec_summary
        investigation.verification_status = ver.get("status")
        investigation.compliance_status = comp.get("overall_status")
        investigation.retry_count = state.get("retry_count", 0)
        investigation.recommendation_json = {
            "funding_plan_id": fplan_id,
            "approval_id": approval_id,
            "optimization": opt,
            "fx_stress": fx,
            "compliance": comp,
            "verification": ver,
            "liquidity_summary": {k: v for k, v in fc.items() if k != "timeline"},
        }
        investigation.completed_at = datetime.now(timezone.utc)
        db.commit()

        record_audit(
            db=db,
            actor=state["triggered_by"],
            event_type="ai_investigation_completed",
            resource_type="investigation",
            resource_id=investigation.id,
            investigation_id=investigation.id,
            new_state={
                "status": investigation.status,
                "execution_mode": state["execution_mode"],
                "funding_plan_id": fplan_id,
                "verification_status": ver.get("status"),
                "compliance_status": comp.get("overall_status"),
            },
            details=exec_summary[:500],
            calculation_snapshot={
                "required_funding_usd": opt.get("required_amount_usd", 0),
                "total_cost_usd": opt.get("total_cost_usd", 0),
                "savings_usd": opt.get("savings_usd", 0),
            },
        )
        return {
            "funding_plan_id": fplan_id,
            "approval_id": approval_id,
            "final_summary": exec_summary,
            "agent_summaries": [*state["agent_summaries"], s],
        }

    # Build LangGraph StateGraph
    graph = StateGraph(TreasuryGraphState)
    graph.add_node("treasury_manager", treasury_manager_node)
    graph.add_node("cash_flow", cash_flow_node)
    graph.add_node("liquidity", liquidity_node)
    graph.add_node("fx_risk", fx_risk_node)
    graph.add_node("funding", funding_node)
    graph.add_node("optimization", optimization_node)
    graph.add_node("compliance", compliance_node)
    graph.add_node("verification", verification_node)
    graph.add_node("reporting", reporting_node)

    graph.set_entry_point("treasury_manager")
    graph.add_edge("treasury_manager", "cash_flow")
    graph.add_edge("cash_flow", "liquidity")
    graph.add_edge("liquidity", "fx_risk")
    graph.add_edge("fx_risk", "funding")
    graph.add_edge("funding", "optimization")
    graph.add_edge("optimization", "compliance")
    graph.add_edge("compliance", "verification")
    graph.add_conditional_edges(
        "verification",
        after_verification,
        {"optimization": "optimization", "reporting": "reporting"},
    )
    graph.add_edge("reporting", END)

    compiled = graph.compile()

    initial_state: TreasuryGraphState = {
        "user_query": user_query,
        "entity_code": resolved_entity_code,
        "horizon_days": horizon_days,
        "duration_days": duration_days,
        "fx_stress_rate": fx_stress_rate or 1.46,
        "custom_source_limits": custom_source_limits,
        "auto_submit_approval": auto_submit_approval,
        "triggered_by": triggered_by,
        "execution_mode": llm_status.mode,
        "llm_model": llm_status.model,
        "retry_count": 0,
        "agent_summaries": [],
    }

    final_state = compiled.invoke(initial_state)

    emit("investigation_completed", {
        "status": investigation.status,
        "funding_plan_id": final_state.get("funding_plan_id"),
        "approval_id": final_state.get("approval_id"),
        "verification_status": investigation.verification_status,
        "compliance_status": investigation.compliance_status,
        "summary": final_state.get("final_summary", ""),
    })

    return {
        "investigation_id": investigation.id,
        "title": investigation.title,
        "status": investigation.status,
        "execution_mode": investigation.execution_mode,
        "llm_model": investigation.llm_model,
        "llm_detail": llm_status.detail,
        "summary": final_state.get("final_summary"),
        "funding_plan_id": final_state.get("funding_plan_id"),
        "approval_id": final_state.get("approval_id"),
        "verification_status": investigation.verification_status,
        "compliance_status": investigation.compliance_status,
        "recommendation": investigation.recommendation_json,
        "agent_summaries": final_state.get("agent_summaries", []),
    }
