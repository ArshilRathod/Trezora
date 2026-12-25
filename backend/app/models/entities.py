from datetime import date, datetime, timezone
from decimal import Decimal
import uuid
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str = "") -> str:
    raw = str(uuid.uuid4())
    return f"{prefix}_{raw[:12]}" if prefix else raw


# 1. organizations
class Organization(Base):
    __tablename__ = "organizations"

    id = Column(String(64), primary_key=True, default=lambda: new_id("org"))
    name = Column(String(200), nullable=False)
    code = Column(String(50), unique=True, nullable=False, index=True)
    base_currency = Column(String(10), nullable=False, default="USD")
    description = Column(Text, nullable=True)
    is_synthetic = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    entities = relationship("LegalEntity", back_populates="organization", cascade="all, delete-orphan")


# 2. users
class User(Base):
    __tablename__ = "users"

    id = Column(String(64), primary_key=True, default=lambda: new_id("usr"))
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    email = Column(String(200), unique=True, nullable=False, index=True)
    full_name = Column(String(200), nullable=False)
    role = Column(String(50), nullable=False, default="treasury_manager")
    title = Column(String(120), nullable=True)
    password_hash = Column(String(300), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


# 3. countries
class Country(Base):
    __tablename__ = "countries"

    code = Column(String(10), primary_key=True)
    name = Column(String(120), nullable=False)
    region = Column(String(80), nullable=False)
    default_currency = Column(String(10), nullable=False)


# 4. currencies
class Currency(Base):
    __tablename__ = "currencies"

    code = Column(String(10), primary_key=True)
    name = Column(String(80), nullable=False)
    symbol = Column(String(10), nullable=False)
    minor_units = Column(Integer, nullable=False, default=2)


# 5. data_sources
class DataSource(Base):
    __tablename__ = "data_sources"

    id = Column(String(64), primary_key=True, default=lambda: new_id("src"))
    name = Column(String(150), nullable=False, unique=True)
    source_type = Column(String(60), nullable=False)  # cash_flow, fx, policy, funding, balances, entities
    provider_class = Column(String(150), nullable=False)
    is_synthetic = Column(Boolean, nullable=False, default=True)
    freshness = Column(String(60), nullable=False, default="synthetic_fixture")
    provenance = Column(Text, nullable=True)
    last_synced_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    status = Column(String(40), nullable=False, default="active")


# 6. legal_entities
class LegalEntity(Base):
    __tablename__ = "legal_entities"

    id = Column(String(64), primary_key=True, default=lambda: new_id("ent"))
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    code = Column(String(20), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    country_code = Column(String(10), ForeignKey("countries.code"), nullable=False)
    functional_currency = Column(String(10), ForeignKey("currencies.code"), nullable=False)
    entity_type = Column(String(60), nullable=False, default="subsidiary")
    min_cash_reserve_usd = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    borrowing_limit_usd = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    is_synthetic = Column(Boolean, nullable=False, default=True)
    source_name = Column(String(120), nullable=False, default="SyntheticEntityProvider")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_entity_org_code"),)

    organization = relationship("Organization", back_populates="entities")
    accounts = relationship("BankAccount", back_populates="entity", cascade="all, delete-orphan")


# 7. bank_accounts
class BankAccount(Base):
    __tablename__ = "bank_accounts"

    id = Column(String(64), primary_key=True, default=lambda: new_id("acc"))
    entity_id = Column(String(64), ForeignKey("legal_entities.id", ondelete="CASCADE"), nullable=False, index=True)
    account_number = Column(String(64), nullable=False, unique=True)
    account_name = Column(String(160), nullable=False)
    bank_name = Column(String(160), nullable=False)
    currency = Column(String(10), ForeignKey("currencies.code"), nullable=False)
    account_type = Column(String(60), nullable=False, default="operating")  # operating, treasury, reserve
    is_active = Column(Boolean, nullable=False, default=True)
    is_synthetic = Column(Boolean, nullable=False, default=True)
    source_name = Column(String(120), nullable=False, default="SyntheticAccountBalanceProvider")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    entity = relationship("LegalEntity", back_populates="accounts")
    balances = relationship("AccountBalance", back_populates="account", cascade="all, delete-orphan")


# 8. account_balances
class AccountBalance(Base):
    __tablename__ = "account_balances"

    id = Column(String(64), primary_key=True, default=lambda: new_id("bal"))
    account_id = Column(String(64), ForeignKey("bank_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    as_of_date = Column(Date, nullable=False, index=True)
    balance_local = Column(Numeric(18, 2), nullable=False)
    balance_usd = Column(Numeric(18, 2), nullable=False)
    fx_rate_to_usd = Column(Numeric(18, 6), nullable=False, default=Decimal("1.000000"))
    currency = Column(String(10), ForeignKey("currencies.code"), nullable=False)
    is_synthetic = Column(Boolean, nullable=False, default=True)
    source_name = Column(String(120), nullable=False, default="SyntheticAccountBalanceProvider")
    provenance = Column(String(200), nullable=True)
    recorded_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (UniqueConstraint("account_id", "as_of_date", name="uq_balance_account_date"),)

    account = relationship("BankAccount", back_populates="balances")


# 9. transactions (historical ~12 months)
class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(String(64), primary_key=True, default=lambda: new_id("txn"))
    entity_id = Column(String(64), ForeignKey("legal_entities.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(64), ForeignKey("bank_accounts.id", ondelete="CASCADE"), nullable=False, index=True)
    txn_date = Column(Date, nullable=False, index=True)
    category = Column(String(60), nullable=False)  # customer_receipt, supplier_payment, payroll, debt_repayment, tax, intercompany
    description = Column(String(255), nullable=False)
    amount_local = Column(Numeric(18, 2), nullable=False)
    amount_usd = Column(Numeric(18, 2), nullable=False)
    currency = Column(String(10), ForeignKey("currencies.code"), nullable=False)
    counterparty = Column(String(160), nullable=True)
    direction = Column(String(10), nullable=False)  # inflow, outflow
    is_synthetic = Column(Boolean, nullable=False, default=True)
    source_name = Column(String(120), nullable=False, default="SyntheticCashFlowProvider")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (Index("ix_txn_entity_date", "entity_id", "txn_date"),)


# 10. cash_flows (scheduled & forecasted)
class CashFlow(Base):
    __tablename__ = "cash_flows"

    id = Column(String(64), primary_key=True, default=lambda: new_id("cf"))
    entity_id = Column(String(64), ForeignKey("legal_entities.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id = Column(String(64), ForeignKey("bank_accounts.id", ondelete="SET NULL"), nullable=True)
    flow_date = Column(Date, nullable=False, index=True)
    day_offset = Column(Integer, nullable=False, default=0)
    category = Column(String(60), nullable=False)  # customer_receipt, supplier_payment, payroll, debt_repayment, tax, intercompany
    description = Column(String(255), nullable=False)
    amount_usd = Column(Numeric(18, 2), nullable=False)  # signed: +inflow, -outflow
    amount_local = Column(Numeric(18, 2), nullable=False)
    currency = Column(String(10), ForeignKey("currencies.code"), nullable=False)
    status = Column(String(40), nullable=False, default="scheduled")  # scheduled, projected, settled
    counterparty = Column(String(160), nullable=True)
    confidence = Column(Numeric(5, 2), nullable=False, default=Decimal("1.00"))
    is_synthetic = Column(Boolean, nullable=False, default=True)
    source_name = Column(String(120), nullable=False, default="SyntheticCashFlowProvider")
    provenance = Column(String(200), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (Index("ix_cf_entity_date", "entity_id", "flow_date"),)


# 11. fx_quotes
class FXQuote(Base):
    __tablename__ = "fx_quotes"

    id = Column(String(64), primary_key=True, default=lambda: new_id("fx"))
    base_currency = Column(String(10), ForeignKey("currencies.code"), nullable=False)
    quote_currency = Column(String(10), ForeignKey("currencies.code"), nullable=False)
    rate = Column(Numeric(18, 6), nullable=False)
    as_of_date = Column(Date, nullable=False, index=True)
    is_synthetic = Column(Boolean, nullable=False, default=True)
    freshness = Column(String(60), nullable=False, default="illustrative_synthetic")
    source_name = Column(String(120), nullable=False, default="SyntheticFXProvider")
    notes = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (UniqueConstraint("base_currency", "quote_currency", "as_of_date", name="uq_fx_pair_date"),)


# 12. fx_exposures (explicit tracked exposures for FX Intelligence)
class FXExposure(Base):
    __tablename__ = "fx_exposures"

    id = Column(String(64), primary_key=True, default=lambda: new_id("fxe"))
    entity_id = Column(String(64), ForeignKey("legal_entities.id", ondelete="CASCADE"), nullable=False, index=True)
    exposure_name = Column(String(180), nullable=False)
    exposure_currency = Column(String(10), ForeignKey("currencies.code"), nullable=False)
    reporting_currency = Column(String(10), ForeignKey("currencies.code"), nullable=False)
    amount = Column(Numeric(18, 2), nullable=False)  # in exposure_currency (signed or magnitude)
    exposure_type = Column(String(40), nullable=False)  # payable, receivable, net_position, intercompany
    maturity_date = Column(Date, nullable=True)
    hedge_ratio = Column(Numeric(5, 4), nullable=False, default=Decimal("0.0000"))
    is_synthetic = Column(Boolean, nullable=False, default=True)
    source_name = Column(String(120), nullable=False, default="SyntheticFXProvider")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


# 13. funding_sources
class FundingSource(Base):
    __tablename__ = "funding_sources"

    id = Column(String(64), primary_key=True, default=lambda: new_id("fs"))
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    provider_entity_id = Column(String(64), ForeignKey("legal_entities.id", ondelete="SET NULL"), nullable=True)
    code = Column(String(40), nullable=False, unique=True)
    name = Column(String(160), nullable=False)
    source_type = Column(String(50), nullable=False)  # internal_surplus, intercompany, credit_facility, external_bank
    currency = Column(String(10), ForeignKey("currencies.code"), nullable=False, default="USD")
    max_available_usd = Column(Numeric(18, 2), nullable=False)
    annual_interest_rate = Column(Numeric(10, 6), nullable=False)  # e.g. 0.030000 for 3%
    variable_fee_rate = Column(Numeric(10, 6), nullable=False, default=Decimal("0.000000"))  # e.g. 0.001500 for 0.15%
    fixed_fee_usd = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    max_duration_days = Column(Integer, nullable=False, default=90)
    priority_rank = Column(Integer, nullable=False, default=1)
    policy_notes = Column(Text, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    is_synthetic = Column(Boolean, nullable=False, default=True)
    source_name = Column(String(120), nullable=False, default="SyntheticFundingProvider")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


# 14. funding_limits
class FundingLimit(Base):
    __tablename__ = "funding_limits"

    id = Column(String(64), primary_key=True, default=lambda: new_id("flim"))
    funding_source_id = Column(String(64), ForeignKey("funding_sources.id", ondelete="CASCADE"), nullable=False)
    borrower_entity_id = Column(String(64), ForeignKey("legal_entities.id", ondelete="CASCADE"), nullable=True)
    limit_type = Column(String(60), nullable=False)  # max_intercompany_lending, entity_borrowing_cap, single_source_cap
    max_amount_usd = Column(Numeric(18, 2), nullable=False)
    effective_from = Column(Date, nullable=False)
    effective_to = Column(Date, nullable=True)
    rationale = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


# 15. treasury_policies
class TreasuryPolicy(Base):
    __tablename__ = "treasury_policies"

    id = Column(String(64), primary_key=True, default=lambda: new_id("pol"))
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    code = Column(String(40), nullable=False, unique=True)
    name = Column(String(200), nullable=False)
    category = Column(String(60), nullable=False)  # reserve, intercompany, funding, fx, approval
    rule_key = Column(String(80), nullable=False)
    threshold_value = Column(Numeric(18, 4), nullable=True)
    threshold_unit = Column(String(30), nullable=True)
    approval_level = Column(String(60), nullable=False, default="treasury_manager")
    summary = Column(Text, nullable=False)
    policy_text = Column(Text, nullable=False)
    is_internal_policy = Column(Boolean, nullable=False, default=True)
    is_synthetic = Column(Boolean, nullable=False, default=True)
    version = Column(String(20), nullable=False, default="1.0")
    effective_date = Column(Date, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


# 16. regulatory_documents (placeholder structure for future authoritative sources)
class RegulatoryDocument(Base):
    __tablename__ = "regulatory_documents"

    id = Column(String(64), primary_key=True, default=lambda: new_id("reg"))
    jurisdiction = Column(String(60), nullable=False)
    title = Column(String(240), nullable=False)
    authority = Column(String(160), nullable=False)
    doc_status = Column(String(40), nullable=False, default="placeholder_not_ingested")
    summary = Column(Text, nullable=False)
    source_url = Column(String(500), nullable=True)
    is_authoritative = Column(Boolean, nullable=False, default=False)
    ingested_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


# 17. financial_events
class FinancialEvent(Base):
    __tablename__ = "financial_events"

    id = Column(String(64), primary_key=True, default=lambda: new_id("evt"))
    entity_id = Column(String(64), ForeignKey("legal_entities.id", ondelete="SET NULL"), nullable=True)
    event_type = Column(String(60), nullable=False)  # liquidity_warning, reserve_breach, fx_alert, optimization_run
    severity = Column(String(20), nullable=False, default="info")  # info, warning, critical
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    amount_usd = Column(Numeric(18, 2), nullable=True)
    event_date = Column(Date, nullable=False)
    is_resolved = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


# 18. investigations
class Investigation(Base):
    __tablename__ = "investigations"

    id = Column(String(64), primary_key=True, default=lambda: new_id("inv"))
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    entity_id = Column(String(64), ForeignKey("legal_entities.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(240), nullable=False)
    user_query = Column(Text, nullable=False)
    status = Column(String(40), nullable=False, default="running")  # running, completed, failed, awaiting_approval
    execution_mode = Column(String(50), nullable=False, default="deterministic_fallback")  # ollama_llm, deterministic_fallback
    llm_model = Column(String(80), nullable=True)
    plan_json = Column(JSON, nullable=True)
    summary = Column(Text, nullable=True)
    recommendation_json = Column(JSON, nullable=True)
    verification_status = Column(String(40), nullable=True)  # verified, rejected, pending
    compliance_status = Column(String(40), nullable=True)  # pass, fail, review_required
    retry_count = Column(Integer, nullable=False, default=0)
    triggered_by = Column(String(120), nullable=False, default="system")
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    agent_runs = relationship("AgentRun", back_populates="investigation", cascade="all, delete-orphan")


# 19. agent_runs
class AgentRun(Base):
    __tablename__ = "agent_runs"

    id = Column(String(64), primary_key=True, default=lambda: new_id("arun"))
    investigation_id = Column(String(64), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name = Column(String(80), nullable=False)
    status = Column(String(40), nullable=False, default="running")  # running, completed, failed, skipped
    attempt = Column(Integer, nullable=False, default=1)
    reasoning_summary = Column(Text, nullable=True)
    structured_output = Column(JSON, nullable=True)
    evidence_refs = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    investigation = relationship("Investigation", back_populates="agent_runs")
    tool_logs = relationship("AgentToolLog", back_populates="agent_run", cascade="all, delete-orphan")


# 20. agent_tool_logs
class AgentToolLog(Base):
    __tablename__ = "agent_tool_logs"

    id = Column(String(64), primary_key=True, default=lambda: new_id("tlog"))
    investigation_id = Column(String(64), ForeignKey("investigations.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_run_id = Column(String(64), ForeignKey("agent_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    tool_name = Column(String(100), nullable=False)
    tool_input = Column(JSON, nullable=True)
    tool_output = Column(JSON, nullable=True)
    status = Column(String(30), nullable=False, default="success")  # success, error
    error_message = Column(Text, nullable=True)
    duration_ms = Column(Integer, nullable=False, default=0)
    executed_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    agent_run = relationship("AgentRun", back_populates="tool_logs")


# 21. funding_plans
class FundingPlan(Base):
    __tablename__ = "funding_plans"

    id = Column(String(64), primary_key=True, default=lambda: new_id("fplan"))
    investigation_id = Column(String(64), ForeignKey("investigations.id", ondelete="SET NULL"), nullable=True)
    entity_id = Column(String(64), ForeignKey("legal_entities.id", ondelete="CASCADE"), nullable=False)
    scenario_id = Column(String(64), ForeignKey("scenarios.id", ondelete="SET NULL"), nullable=True)
    plan_name = Column(String(200), nullable=False)
    required_amount_usd = Column(Numeric(18, 2), nullable=False)
    allocated_amount_usd = Column(Numeric(18, 2), nullable=False)
    duration_days = Column(Integer, nullable=False, default=30)
    total_cost_usd = Column(Numeric(18, 2), nullable=False)
    alternative_cost_usd = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    savings_usd = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    solver_status = Column(String(60), nullable=False)
    feasibility_status = Column(String(40), nullable=False)
    assumptions_json = Column(JSON, nullable=True)
    constraints_json = Column(JSON, nullable=True)
    explanation = Column(Text, nullable=True)
    verification_passed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    allocations = relationship("FundingAllocation", back_populates="plan", cascade="all, delete-orphan")


# 22. funding_allocations
class FundingAllocation(Base):
    __tablename__ = "funding_allocations"

    id = Column(String(64), primary_key=True, default=lambda: new_id("falloc"))
    funding_plan_id = Column(String(64), ForeignKey("funding_plans.id", ondelete="CASCADE"), nullable=False, index=True)
    funding_source_id = Column(String(64), ForeignKey("funding_sources.id", ondelete="SET NULL"), nullable=True)
    source_name = Column(String(160), nullable=False)
    source_code = Column(String(40), nullable=False)
    allocated_amount_usd = Column(Numeric(18, 2), nullable=False)
    annual_interest_rate = Column(Numeric(10, 6), nullable=False)
    variable_fee_rate = Column(Numeric(10, 6), nullable=False)
    fixed_fee_usd = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    interest_cost_usd = Column(Numeric(18, 2), nullable=False)
    variable_fee_cost_usd = Column(Numeric(18, 2), nullable=False)
    total_cost_usd = Column(Numeric(18, 2), nullable=False)

    plan = relationship("FundingPlan", back_populates="allocations")


# 23. scenarios
class Scenario(Base):
    __tablename__ = "scenarios"

    id = Column(String(64), primary_key=True, default=lambda: new_id("scn"))
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    entity_id = Column(String(64), ForeignKey("legal_entities.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    is_baseline = Column(Boolean, nullable=False, default=False)
    parameters_json = Column(JSON, nullable=False)
    created_by = Column(String(120), nullable=False, default="system")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    results = relationship("ScenarioResult", back_populates="scenario", cascade="all, delete-orphan")


# 24. scenario_results
class ScenarioResult(Base):
    __tablename__ = "scenario_results"

    id = Column(String(64), primary_key=True, default=lambda: new_id("scnr"))
    scenario_id = Column(String(64), ForeignKey("scenarios.id", ondelete="CASCADE"), nullable=False, index=True)
    required_funding_usd = Column(Numeric(18, 2), nullable=False)
    min_projected_balance_usd = Column(Numeric(18, 2), nullable=False)
    total_funding_cost_usd = Column(Numeric(18, 2), nullable=False)
    alternative_cost_usd = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    cost_diff_vs_baseline_usd = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    liquidity_diff_vs_baseline_usd = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    risk_level = Column(String(40), nullable=False, default="medium")
    feasibility_status = Column(String(40), nullable=False, default="optimal")
    result_json = Column(JSON, nullable=False)
    explanation = Column(Text, nullable=True)
    computed_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    scenario = relationship("Scenario", back_populates="results")


# 25. approvals
class Approval(Base):
    __tablename__ = "approvals"

    id = Column(String(64), primary_key=True, default=lambda: new_id("apr"))
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    investigation_id = Column(String(64), ForeignKey("investigations.id", ondelete="SET NULL"), nullable=True)
    funding_plan_id = Column(String(64), ForeignKey("funding_plans.id", ondelete="SET NULL"), nullable=True)
    entity_id = Column(String(64), ForeignKey("legal_entities.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(240), nullable=False)
    proposed_action = Column(Text, nullable=False)
    financial_rationale = Column(Text, nullable=False)
    estimated_cost_usd = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    required_funding_usd = Column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    risk_assessment = Column(Text, nullable=True)
    compliance_status = Column(String(40), nullable=False, default="review_required")
    verification_status = Column(String(40), nullable=False, default="pending")
    required_approval_level = Column(String(60), nullable=False, default="treasury_manager")
    status = Column(String(30), nullable=False, default="pending", index=True)  # pending, approved, rejected, expired
    allocation_summary_json = Column(JSON, nullable=True)
    evidence_json = Column(JSON, nullable=True)
    requested_by = Column(String(120), nullable=False)
    reviewed_by = Column(String(120), nullable=True)
    reviewer_comments = Column(Text, nullable=True)
    requested_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)


# 26. audit_logs (append-only style)
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(64), primary_key=True, default=lambda: new_id("aud"))
    actor = Column(String(120), nullable=False, index=True)
    actor_role = Column(String(60), nullable=True)
    event_type = Column(String(80), nullable=False, index=True)
    resource_type = Column(String(60), nullable=False)
    resource_id = Column(String(64), nullable=True, index=True)
    investigation_id = Column(String(64), nullable=True, index=True)
    previous_state = Column(JSON, nullable=True)
    new_state = Column(JSON, nullable=True)
    details = Column(Text, nullable=True)
    calculation_snapshot = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


# 27. reports
class Report(Base):
    __tablename__ = "reports"

    id = Column(String(64), primary_key=True, default=lambda: new_id("rpt"))
    organization_id = Column(String(64), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    report_type = Column(String(80), nullable=False)
    title = Column(String(240), nullable=False)
    generated_by = Column(String(120), nullable=False)
    parameters_json = Column(JSON, nullable=True)
    payload_json = Column(JSON, nullable=False)
    is_synthetic = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
