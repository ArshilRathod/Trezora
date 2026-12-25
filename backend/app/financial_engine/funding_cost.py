"""Deterministic Funding Cost Calculator (documented simple-interest + fees model).

Documented Formula:
  Interest Cost = Principal × Annual Interest Rate × (Days / 365)
  Variable Fee  = Principal × Variable Fee Rate
  Total Cost    = Interest Cost + Variable Fee + Fixed Fee
"""
from decimal import Decimal
from typing import Dict
from app.core.money import d_to_float, round_money, to_decimal


def calculate_source_funding_cost(
    principal_usd: Decimal | float | str,
    annual_interest_rate: Decimal | float | str,
    duration_days: int,
    variable_fee_rate: Decimal | float | str = Decimal("0"),
    fixed_fee_usd: Decimal | float | str = Decimal("0"),
) -> Dict[str, Decimal | float]:
    principal = round_money(principal_usd)
    rate = to_decimal(annual_interest_rate)
    var_fee_rate = to_decimal(variable_fee_rate)
    fix_fee = round_money(fixed_fee_usd) if principal > 0 else Decimal("0.00")

    if principal <= 0:
        return {
            "principal_usd": Decimal("0.00"),
            "interest_cost_usd": Decimal("0.00"),
            "variable_fee_cost_usd": Decimal("0.00"),
            "fixed_fee_usd": Decimal("0.00"),
            "total_cost_usd": Decimal("0.00"),
            "effective_annualized_rate": 0.0,
        }

    days = Decimal(str(duration_days))
    interest = round_money(principal * rate * days / Decimal("365"))
    var_fee = round_money(principal * var_fee_rate)
    total = round_money(interest + var_fee + fix_fee)
    eff_rate = float((total / principal) * (Decimal("365") / days)) if days > 0 else 0.0

    return {
        "principal_usd": principal,
        "interest_cost_usd": interest,
        "variable_fee_cost_usd": var_fee,
        "fixed_fee_usd": fix_fee,
        "total_cost_usd": total,
        "effective_annualized_rate": round(eff_rate, 6),
    }


def cost_dict_to_json(cost: Dict[str, Decimal | float]) -> Dict[str, float]:
    return {
        "principal_usd": d_to_float(cost["principal_usd"]),
        "interest_cost_usd": d_to_float(cost["interest_cost_usd"]),
        "variable_fee_cost_usd": d_to_float(cost["variable_fee_cost_usd"]),
        "fixed_fee_usd": d_to_float(cost["fixed_fee_usd"]),
        "total_cost_usd": d_to_float(cost["total_cost_usd"]),
        "effective_annualized_rate": float(cost["effective_annualized_rate"]),
    }
