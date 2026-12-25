"""Database initialization, idempotent seeding, and deterministic demo reset."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.data_providers.synthetic import (
    SyntheticAccountBalanceProvider,
    SyntheticCashFlowProvider,
    SyntheticEntityProvider,
    SyntheticFXProvider,
    SyntheticFundingSourceProvider,
    SyntheticPolicyProvider,
)
from app.database.session import Base, engine
from app.models.entities import (
    AccountBalance,
    AgentRun,
    AgentToolLog,
    Approval,
    AuditLog,
    BankAccount,
    CashFlow,
    Country,
    Currency,
    DataSource,
    FXExposure,
    FXQuote,
    FinancialEvent,
    FundingAllocation,
    FundingLimit,
    FundingPlan,
    FundingSource,
    Investigation,
    LegalEntity,
    Organization,
    RegulatoryDocument,
    Report,
    Scenario,
    ScenarioResult,
    Transaction,
    TreasuryPolicy,
    User,
)

settings = get_settings()


def create_tables() -> None:
    Base.metadata.create_all(bind=engine)


def get_base_date() -> date:
    return date.fromisoformat(settings.DEMO_BASE_DATE)


def seed_database(db: Session, force_reset: bool = False) -> dict:
    """Populate database with deterministic synthetic demonstration data."""
    if not force_reset:
        existing_org = db.query(Organization).filter_by(code="AURELIA_GLOBAL").first()
        if existing_org:
            return {"status": "already_seeded", "organization_id": existing_org.id}

    if force_reset:
        # Clear operational and fixture tables in FK-safe order
        for model in [
            AgentToolLog,
            AgentRun,
            Approval,
            FundingAllocation,
            FundingPlan,
            ScenarioResult,
            Scenario,
            Investigation,
            AuditLog,
            Report,
            FinancialEvent,
            FXExposure,
            FXQuote,
            FundingLimit,
            FundingSource,
            TreasuryPolicy,
            RegulatoryDocument,
            CashFlow,
            Transaction,
            AccountBalance,
            BankAccount,
            LegalEntity,
            User,
            DataSource,
            Organization,
            Country,
            Currency,
        ]:
            db.query(model).delete()
        db.commit()

    base_date = get_base_date()

    entity_provider = SyntheticEntityProvider()
    account_provider = SyntheticAccountBalanceProvider()
    cashflow_provider = SyntheticCashFlowProvider(seed=settings.DEMO_SEED)
    fx_provider = SyntheticFXProvider()
    funding_provider = SyntheticFundingSourceProvider()
    policy_provider = SyntheticPolicyProvider()

    # 1. Countries & Currencies
    for c in entity_provider.get_countries():
        db.add(Country(**c))
    for cur in entity_provider.get_currencies():
        db.add(Currency(**cur))
    db.flush()

    # 2. Organization
    org = Organization(
        name="Aurelia Global Holdings",
        code="AURELIA_GLOBAL",
        base_currency="USD",
        description="Fictional multinational enterprise group for TREZORA AI hackathon demonstration (synthetic data only).",
        is_synthetic=True,
    )
    db.add(org)
    db.flush()

    # 3. Demo Users (RBAC)
    demo_users = [
        ("admin@trezora.demo", "Arjun Mehta", "administrator", "Group Treasury Administrator", "demo1234"),
        ("manager@trezora.demo", "Priya Nair", "treasury_manager", "Global Treasury Manager", "demo1234"),
        ("analyst@trezora.demo", "David Chen", "treasury_analyst", "Senior Liquidity Analyst", "demo1234"),
        ("approver@trezora.demo", "Elena Rostova", "approver", "VP Treasury & CFO Delegate", "demo1234"),
        ("viewer@trezora.demo", "Liam Brooks", "viewer", "Internal Audit Observer", "demo1234"),
    ]
    for email, name, role, title, pwd in demo_users:
        db.add(
            User(
                organization_id=org.id,
                email=email,
                full_name=name,
                role=role,
                title=title,
                password_hash=hash_password(pwd),
                is_active=True,
            )
        )

    # 4. Data Sources catalog (for modular integration layer transparency)
    sources = [
        ("SyntheticEntityProvider", "entities", "app.data_providers.synthetic.SyntheticEntityProvider", "Static deterministic group hierarchy (6 entities, 6 currencies)"),
        ("SyntheticAccountBalanceProvider", "balances", "app.data_providers.synthetic.SyntheticAccountBalanceProvider", "Deterministic opening bank balances totaling USD 26.0M"),
        ("SyntheticCashFlowProvider", "cash_flow", "app.data_providers.synthetic.SyntheticCashFlowProvider", "Seeded 12-month history + 90-day schedule (USD 23.0M 30d obligations)"),
        ("SyntheticFXProvider", "fx", "app.data_providers.synthetic.SyntheticFXProvider", "Illustrative synthetic FX spot rates (NOT live market quotes)"),
        ("SyntheticFundingProvider", "funding", "app.data_providers.synthetic.SyntheticFundingSourceProvider", "Illustrative intercompany pools and external bank facility"),
        ("SyntheticPolicyProvider", "policy", "app.data_providers.synthetic.SyntheticPolicyProvider", "Internal corporate policy JSON fixtures (NOT external regulation)"),
    ]
    for s_name, s_type, s_cls, prov in sources:
        db.add(
            DataSource(
                name=s_name,
                source_type=s_type,
                provider_class=s_cls,
                is_synthetic=True,
                freshness="synthetic_fixture",
                provenance=prov,
                status="active",
            )
        )

    # 5. Legal Entities
    entity_map = {}
    for e in entity_provider.get_entities():
        ent = LegalEntity(
            organization_id=org.id,
            is_synthetic=True,
            source_name=entity_provider.source_name,
            **e,
        )
        db.add(ent)
        db.flush()
        entity_map[e["code"]] = ent

    # 6. Bank Accounts & Opening Balances
    account_map = {}
    for acc in account_provider.get_accounts():
        ent = entity_map[acc["entity_code"]]
        ba = BankAccount(
            entity_id=ent.id,
            account_number=acc["account_number"],
            account_name=acc["account_name"],
            bank_name=acc["bank_name"],
            currency=acc["currency"],
            account_type=acc["account_type"],
            is_synthetic=True,
            source_name=account_provider.source_name,
        )
        db.add(ba)
        db.flush()
        account_map[acc["account_number"]] = ba

    for bal in account_provider.get_opening_balances(base_date):
        ba = account_map[bal["account_number"]]
        db.add(
            AccountBalance(
                account_id=ba.id,
                as_of_date=bal["as_of_date"],
                balance_local=bal["balance_local"],
                balance_usd=bal["balance_usd"],
                fx_rate_to_usd=bal["fx_rate_to_usd"],
                currency=bal["currency"],
                is_synthetic=True,
                source_name=account_provider.source_name,
                provenance=bal["provenance"],
            )
        )

    # 7. Historical Transactions (12 months)
    for txn in cashflow_provider.get_historical_transactions(base_date, months=12):
        db.add(
            Transaction(
                entity_id=entity_map[txn["entity_code"]].id,
                account_id=account_map[txn["account_number"]].id,
                txn_date=txn["txn_date"],
                category=txn["category"],
                description=txn["description"],
                amount_local=txn["amount_local"],
                amount_usd=txn["amount_usd"],
                currency=txn["currency"],
                counterparty=txn["counterparty"],
                direction=txn["direction"],
                is_synthetic=True,
                source_name=cashflow_provider.source_name,
            )
        )

    # 8. Scheduled & Projected Cash Flows
    for cf in cashflow_provider.get_scheduled_cash_flows(base_date):
        db.add(
            CashFlow(
                entity_id=entity_map[cf["entity_code"]].id,
                account_id=account_map[cf["account_number"]].id,
                flow_date=cf["flow_date"],
                day_offset=cf["day_offset"],
                category=cf["category"],
                description=cf["description"],
                amount_usd=cf["amount_usd"],
                amount_local=cf["amount_local"],
                currency=cf["currency"],
                status=cf["status"],
                counterparty=cf["counterparty"],
                confidence=cf["confidence"],
                is_synthetic=True,
                source_name=cashflow_provider.source_name,
                provenance=cf["provenance"],
            )
        )

    # 9. FX Quotes & Exposures
    for q in fx_provider.get_quotes(base_date):
        db.add(
            FXQuote(
                is_synthetic=True,
                freshness="illustrative_synthetic",
                source_name=fx_provider.source_name,
                **q,
            )
        )
    for exp in fx_provider.get_exposures(base_date):
        db.add(
            FXExposure(
                entity_id=entity_map[exp["entity_code"]].id,
                exposure_name=exp["exposure_name"],
                exposure_currency=exp["exposure_currency"],
                reporting_currency=exp["reporting_currency"],
                amount=exp["amount"],
                exposure_type=exp["exposure_type"],
                maturity_date=exp["maturity_date"],
                hedge_ratio=exp["hedge_ratio"],
                is_synthetic=True,
                source_name=fx_provider.source_name,
            )
        )

    # 10. Funding Sources & Limits
    for fs in funding_provider.get_funding_sources():
        provider_ent = entity_map.get(fs["provider_entity_code"]) if fs["provider_entity_code"] else None
        source = FundingSource(
            organization_id=org.id,
            provider_entity_id=provider_ent.id if provider_ent else None,
            code=fs["code"],
            name=fs["name"],
            source_type=fs["source_type"],
            currency=fs["currency"],
            max_available_usd=fs["max_available_usd"],
            annual_interest_rate=fs["annual_interest_rate"],
            variable_fee_rate=fs["variable_fee_rate"],
            fixed_fee_usd=fs["fixed_fee_usd"],
            max_duration_days=fs["max_duration_days"],
            priority_rank=fs["priority_rank"],
            policy_notes=fs["policy_notes"],
            is_active=True,
            is_synthetic=True,
            source_name=funding_provider.source_name,
        )
        db.add(source)
        db.flush()
        db.add(
            FundingLimit(
                funding_source_id=source.id,
                borrower_entity_id=entity_map["US"].id,
                limit_type="max_intercompany_lending" if fs["source_type"] == "intercompany" else "entity_borrowing_cap",
                max_amount_usd=fs["max_available_usd"],
                effective_from=base_date,
                rationale=fs["policy_notes"],
            )
        )

    # 11. Internal Treasury Policies
    for pol in policy_provider.get_policies():
        db.add(
            TreasuryPolicy(
                organization_id=org.id,
                code=pol["code"],
                name=pol["name"],
                category=pol["category"],
                rule_key=pol["rule_key"],
                threshold_value=Decimal(str(pol["threshold_value"])),
                threshold_unit=pol["threshold_unit"],
                approval_level=pol["approval_level"],
                summary=pol["summary"],
                policy_text=pol["policy_text"],
                is_internal_policy=True,
                is_synthetic=True,
                version=pol["version"],
                effective_date=date.fromisoformat(pol["effective_date"]),
            )
        )

    # 12. Regulatory Document placeholders (clearly NOT authoritative/fabricated)
    db.add_all(
        [
            RegulatoryDocument(
                jurisdiction="GIFT IFSC (India)",
                title="IFSCA Foreign Exchange & Treasury Center Framework (Placeholder Slot)",
                authority="International Financial Services Centres Authority (Future Integration)",
                doc_status="placeholder_not_ingested",
                summary="Architectural slot reserved for future ingestion of verified authoritative IFSCA circulars. No regulatory citations are asserted or fabricated in this prototype.",
                is_authoritative=False,
            ),
            RegulatoryDocument(
                jurisdiction="India",
                title="RBI Overseas Investment & FEMA Guidelines (Placeholder Slot)",
                authority="Reserve Bank of India (Future Integration)",
                doc_status="placeholder_not_ingested",
                summary="Architectural slot reserved for future authoritative regulatory document feeds. Prototype compliance checks evaluate synthetic internal corporate policies only.",
                is_authoritative=False,
            ),
        ]
    )

    # 13. Initial Financial Events (alerts computed from primary demo scenario)
    db.add_all(
        [
            FinancialEvent(
                entity_id=entity_map["US"].id,
                event_type="reserve_breach",
                severity="warning",
                title="US Subsidiary Reserve Breach Projected (Day 5)",
                description="Scheduled US payroll (-USD 1.0M) drops projected closing balance to USD 0.5M, breaching the USD 1.0M minimum reserve policy by USD 0.5M.",
                amount_usd=Decimal("-500000.00"),
                event_date=base_date + timedelta(days=5),
            ),
            FinancialEvent(
                entity_id=entity_map["US"].id,
                event_type="liquidity_shortage",
                severity="critical",
                title="US Cumulative Liquidity Deficit Projected (Day 7)",
                description="Debt repayment (-USD 3.0M) pushes projected US balance to -USD 2.5M. Total funding required to restore USD 1.0M minimum reserve is USD 3.5M.",
                amount_usd=Decimal("-3500000.00"),
                event_date=base_date + timedelta(days=7),
            ),
            FinancialEvent(
                entity_id=entity_map["US"].id,
                event_type="fx_alert",
                severity="info",
                title="USD/SGD Exposure Under Watch (USD 3.5M)",
                description="Illustrative synthetic FX spot rate is 1 USD = 1.35 SGD. Run FX stress testing to inspect SGD valuation impact under adverse volatility.",
                amount_usd=Decimal("3500000.00"),
                event_date=base_date,
            ),
        ]
    )

    # 14. Baseline Audit Record
    db.add(
        AuditLog(
            actor="system_seed",
            actor_role="system",
            event_type="demo_data_reset" if force_reset else "demo_data_initialized",
            resource_type="organization",
            resource_id=org.id,
            new_state={
                "organization": org.name,
                "entities": len(entity_map),
                "accounts": len(account_map),
                "base_date": base_date.isoformat(),
                "seed": settings.DEMO_SEED,
                "is_synthetic": True,
            },
            details="Initialized deterministic synthetic demonstration fixtures for TREZORA AI.",
        )
    )

    db.commit()
    return {
        "status": "reset_complete" if force_reset else "seeded",
        "organization_id": org.id,
        "entities_count": len(entity_map),
        "accounts_count": len(account_map),
        "base_date": base_date.isoformat(),
    }
