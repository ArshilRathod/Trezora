"""Comprehensive test suite for TREZORA AI financial engine, optimizer, agents, and API."""
from decimal import Decimal
import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ["DATABASE_URL"] = "sqlite:///./test_trezora.db"
os.environ["ENABLE_LLM"] = "false"

from app.agents.orchestrator import run_multi_agent_investigation
from app.database.init_db import create_tables, seed_database
from app.database.session import SessionLocal, engine, Base
from app.financial_engine.funding_cost import calculate_source_funding_cost
from app.financial_engine.fx import calculate_fx_stress, convert_currency
from app.financial_engine.liquidity import compute_global_treasury_summary, forecast_entity_liquidity
from app.financial_engine.verification import verify_funding_plan
from app.main import app
from app.models.entities import AgentToolLog, LegalEntity
from app.optimization.optimizer import optimize_funding


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    Base.metadata.drop_all(bind=engine)
    create_tables()
    db = SessionLocal()
    try:
        seed_database(db, force_reset=True)
    finally:
        db.close()
    yield
    Base.metadata.drop_all(bind=engine)
    test_db_file = Path("./test_trezora.db")
    if test_db_file.exists():
        test_db_file.unlink()


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client():
    return TestClient(app)


# ---- 1. Financial Engine Tests ----

def test_group_global_position_matches_demo_spec(db):
    summary = compute_global_treasury_summary(db, horizon_days=30)
    assert summary["total_global_cash_usd"] == 26_000_000.0
    assert summary["total_obligations_usd"] == 23_000_000.0
    assert summary["net_liquidity_position_usd"] == 3_000_000.0
    assert summary["legal_entities_count"] == 6
    assert summary["currencies_count"] == 6
    assert summary["is_synthetic"] is True


def test_us_subsidiary_day_by_day_forecast(db):
    us = db.query(LegalEntity).filter_by(code="US").first()
    fc = forecast_entity_liquidity(db, us, horizon_days=30)
    by_day = {pt["day"]: pt["closing_balance_usd"] for pt in fc["timeline"]}
    assert by_day[0] == 5_000_000.0
    assert by_day[1] == 5_500_000.0
    assert by_day[3] == 1_500_000.0
    assert by_day[5] == 500_000.0
    assert by_day[7] == -2_500_000.0
    assert fc["first_breach_day"] == 5
    assert fc["first_breach_shortfall_usd"] == 500_000.0
    assert fc["required_funding_usd"] == 3_500_000.0


def test_funding_cost_simple_interest_decimal():
    sg = calculate_source_funding_cost(2_000_000, Decimal("0.03"), 30, Decimal("0.0015"), 0)
    assert sg["interest_cost_usd"] == Decimal("4931.51")
    assert sg["variable_fee_cost_usd"] == Decimal("3000.00")
    assert sg["total_cost_usd"] == Decimal("7931.51")

    uk = calculate_source_funding_cost(1_500_000, Decimal("0.04"), 30, Decimal("0.0025"), 0)
    assert uk["interest_cost_usd"] == Decimal("4931.51")
    assert uk["variable_fee_cost_usd"] == Decimal("3750.00")
    assert uk["total_cost_usd"] == Decimal("8681.51")

    bank = calculate_source_funding_cost(3_500_000, Decimal("0.07"), 30, Decimal("0"), 0)
    assert bank["total_cost_usd"] == Decimal("20136.99")


def test_fx_stress_and_conversion():
    res = calculate_fx_stress(
        amount=3_500_000,
        base_currency="USD",
        quote_currency="SGD",
        base_rate=1.35,
        stress_rate=1.46,
    )
    assert res["base_value"] == 4_725_000.0
    assert res["stress_value"] == 5_110_000.0
    assert res["absolute_difference"] == 385_000.0
    assert res["percentage_difference"] == 8.15
    assert res["is_synthetic_rate"] is True

    conv = convert_currency(1_000_000, "USD", "SGD", 1.35)
    assert conv["converted_amount"] == 1_350_000.0


# ---- 2. Optimization Tests ----

def _base_sources(sg_limit=2_000_000.0):
    return [
        {"id": "1", "code": "IC_SG", "name": "Singapore Pool", "source_type": "intercompany", "currency": "USD", "max_available_usd": sg_limit, "annual_interest_rate": 0.03, "variable_fee_rate": 0.0015, "fixed_fee_usd": 0.0, "max_duration_days": 90, "is_active": True},
        {"id": "2", "code": "IC_UK", "name": "UK Pool", "source_type": "intercompany", "currency": "USD", "max_available_usd": 2_000_000.0, "annual_interest_rate": 0.04, "variable_fee_rate": 0.0025, "fixed_fee_usd": 0.0, "max_duration_days": 90, "is_active": True},
        {"id": "3", "code": "EXT_BANK", "name": "External Bank", "source_type": "external_bank", "currency": "USD", "max_available_usd": 5_000_000.0, "annual_interest_rate": 0.07, "variable_fee_rate": 0.0005, "fixed_fee_usd": 0.0, "max_duration_days": 180, "is_active": True},
    ]


def test_optimizer_initial_allocation():
    opt = optimize_funding(3_500_000, _base_sources(2_000_000), duration_days=30)
    assert opt["solver_status"] == "OPTIMAL"
    by_code = {a["source_code"]: a["allocated_amount_usd"] for a in opt["allocations"]}
    assert by_code["IC_SG"] == 2_000_000.0
    assert by_code["IC_UK"] == 1_500_000.0
    assert by_code["EXT_BANK"] == 0.0
    assert abs(opt["total_cost_usd"] - 16_613.02) < 0.05
    # Bank-only interest = 20,136.99 + 0.05% drawdown fee (1,750.00) = 21,886.99
    assert abs(opt["alternative_bank_only_cost_usd"] - 21_886.99) < 0.05
    assert opt["savings_usd"] > 5_000.0


def test_optimizer_changed_singapore_limit():
    opt = optimize_funding(3_500_000, _base_sources(1_000_000), duration_days=30)
    assert opt["solver_status"] == "OPTIMAL"
    by_code = {a["source_code"]: a["allocated_amount_usd"] for a in opt["allocations"]}
    assert by_code["IC_SG"] == 1_000_000.0
    assert by_code["IC_UK"] == 2_000_000.0
    assert by_code["EXT_BANK"] == 500_000.0
    assert abs(opt["total_cost_usd"] - 18_667.80) < 0.05


def test_optimizer_infeasible_scenario():
    opt = optimize_funding(20_000_000, _base_sources(2_000_000), duration_days=30)
    assert opt["solver_status"] == "INFEASIBLE"
    assert opt["feasibility_status"] == "infeasible_insufficient_capacity"


# ---- 3. Verification Failure Catch Test ----

def test_verification_catches_tampered_cost_and_limit():
    opt = optimize_funding(3_500_000, _base_sources(2_000_000), duration_days=30)
    # Tamper with reported cost
    bad_ver = verify_funding_plan(
        required_amount_usd=3_500_000,
        allocations=opt["allocations"],
        reported_total_cost_usd=10_000.0,  # WRONG!
        duration_days=30,
        min_projected_balance_before_funding_usd=-2_500_000,
        min_reserve_usd=1_000_000,
        source_limits_by_code={"IC_SG": Decimal("1000000"), "IC_UK": Decimal("2000000"), "EXT_BANK": Decimal("5000000")},  # SG violated!
    )
    assert bad_ver["verified"] is False
    assert bad_ver["status"] == "rejected"
    assert len(bad_ver["issues"]) >= 2


# ---- 4. Multi-Agent LangGraph Orchestration Test ----

def test_multi_agent_workflow_executes_real_tools(db):
    res = run_multi_agent_investigation(
        db=db,
        user_query="Investigate US liquidity shortage and optimize funding",
        entity_code="US",
        horizon_days=30,
        duration_days=30,
        fx_stress_rate=1.46,
        auto_submit_approval=True,
        triggered_by="pytest_runner",
    )
    assert res["execution_mode"] == "deterministic_fallback"
    assert res["verification_status"] == "verified"
    assert res["funding_plan_id"] is not None
    assert res["approval_id"] is not None
    assert len(res["agent_summaries"]) == 9

    logs = db.query(AgentToolLog).filter_by(investigation_id=res["investigation_id"]).all()
    tool_names = {l.tool_name for l in logs}
    assert "get_cash_flow_records" in tool_names
    assert "evaluate_entity_liquidity" in tool_names
    assert "run_fx_stress_test" in tool_names
    assert "optimize_funding_ortools" in tool_names
    assert "evaluate_internal_policies" in tool_names
    assert "independent_verify_funding_plan" in tool_names


# ---- 5. API Integration & RBAC Approval Test ----

def test_end_to_end_api_flow(client):
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json()["database_ok"] is True

    dash = client.get("/api/treasury/dashboard")
    assert dash.status_code == 200
    assert dash.json()["total_global_cash_usd"] == 26_000_000.0

    # Scenario Lab comparison (SG 2M -> 1M)
    scn = client.post("/api/scenarios/run", json={
        "name": "SG Limit Halved",
        "entity_code": "US",
        "source_limits": {"IC_SG": 1_000_000},
        "fx_stress_rate": 1.46,
        "save": True,
    })
    assert scn.status_code == 200
    assert scn.json()["comparison"]["cost_diff_vs_baseline_usd"] > 1800.0

    # Copilot query
    cop = client.post("/api/copilot/query", json={"question": "Why is our US subsidiary facing a liquidity shortage?"})
    assert cop.status_code == 200
    assert "3,500,000" in cop.json()["answer"]
    assert len(cop.json()["tool_calls"]) >= 1

    # RBAC check: viewer cannot approve
    viewer_tok = client.post("/api/auth/login", json={"email": "viewer@trezora.demo", "password": "demo1234"}).json()["access_token"]
    admin_tok = client.post("/api/auth/login", json={"email": "admin@trezora.demo", "password": "demo1234"}).json()["access_token"]
    approvals = client.get("/api/approvals?status=pending").json()
    assert len(approvals) >= 1
    ap_id = approvals[0]["id"]

    denied = client.post(
        f"/api/approvals/{ap_id}/approve",
        json={"comments": "Trying as viewer"},
        headers={"Authorization": f"Bearer {viewer_tok}"},
    )
    assert denied.status_code == 403

    # Part 3 governance: administrator CANNOT approve plans above USD 1,000,000
    admin_denied = client.post(
        f"/api/approvals/{ap_id}/approve",
        json={"comments": "Trying as administrator"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert admin_denied.status_code == 403

    # Part 3 governance: self-approval is blocked
    db_sess = SessionLocal()
    try:
        from app.models.entities import Approval
        ap_obj = db_sess.query(Approval).filter_by(id=ap_id).first()
        orig_submitter = ap_obj.requested_by
        ap_obj.requested_by = "approver@trezora.demo"
        db_sess.commit()
    finally:
        db_sess.close()

    approver_tok = client.post("/api/auth/login", json={"email": "approver@trezora.demo", "password": "demo1234"}).json()["access_token"]
    self_denied = client.post(
        f"/api/approvals/{ap_id}/approve",
        json={"comments": "Trying self-approval"},
        headers={"Authorization": f"Bearer {approver_tok}"},
    )
    assert self_denied.status_code == 403

    db_sess = SessionLocal()
    try:
        from app.models.entities import Approval
        ap_obj = db_sess.query(Approval).filter_by(id=ap_id).first()
        ap_obj.requested_by = orig_submitter
        db_sess.commit()
    finally:
        db_sess.close()

    # Approver CAN approve another user's request
    ok = client.post(
        f"/api/approvals/{ap_id}/approve",
        json={"comments": "Approved after reviewing policy checks and cost savings."},
        headers={"Authorization": f"Bearer {approver_tok}"},
    )
    assert ok.status_code == 200
    assert ok.json()["status"] == "approved"

    # Audit log persisted
    audits = client.get("/api/audit?event_type=approval_approved").json()
    assert any(a["resource_id"] == ap_id for a in audits)

    # CSV export works
    csv_resp = client.get("/api/reports/export.csv?report_type=global_treasury")
    assert csv_resp.status_code == 200
    assert "Trezora US Holdings Corp." in csv_resp.text
