"""Deterministic FX Conversion, Valuation Impact, and Stress Testing Engine."""
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List
from app.core.money import d_to_float, round_money, to_decimal


def calculate_fx_stress(
    amount: Decimal | float | str,
    base_currency: str,
    quote_currency: str,
    base_rate: Decimal | float | str,
    stress_rate: Decimal | float | str,
    hedge_ratio: Decimal | float | str = Decimal("0"),
) -> Dict[str, Any]:
    """Compute exact base and stressed converted valuations using Decimal arithmetic.

    Example (spec verification target):
      Exposure: USD 3.5M
      Base rate: 1 USD = 1.35 SGD -> SGD 4,725,000.00
      Stress rate: 1 USD = 1.46 SGD -> SGD 5,110,000.00
      Absolute difference: +SGD 385,000.00
      Percentage difference: +8.15%
    """
    amt = round_money(amount)
    b_rate = to_decimal(base_rate)
    s_rate = to_decimal(stress_rate)
    hedge = to_decimal(hedge_ratio)

    if b_rate <= 0 or s_rate <= 0:
        raise ValueError("Exchange rates must be strictly positive.")
    if amt < 0:
        raise ValueError("Exposure amount must be non-negative.")

    base_value = round_money(amt * b_rate)
    stress_value = round_money(amt * s_rate)
    abs_diff = round_money(stress_value - base_value)
    pct_diff = ((abs_diff / base_value) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if base_value > 0 else Decimal("0.00")

    unhedged_amt = round_money(amt * (Decimal("1.0") - hedge))
    unhedged_impact = round_money(unhedged_amt * (s_rate - b_rate))

    # Build sensitivity ladder (-10% to +15%)
    ladder: List[Dict[str, Any]] = []
    for shock_pct in [-10, -5, -2, 0, 2, 5, 8.15, 10, 15]:
        shock_factor = Decimal("1") + (Decimal(str(shock_pct)) / Decimal("100"))
        r = (b_rate * shock_factor).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        val = round_money(amt * r)
        ladder.append(
            {
                "shock_pct": float(shock_pct),
                "rate": float(r),
                "converted_value": d_to_float(val),
                "delta_vs_base": d_to_float(val - base_value),
            }
        )

    return {
        "base_currency": base_currency.upper(),
        "quote_currency": quote_currency.upper(),
        "exposure_amount": d_to_float(amt),
        "hedge_ratio": float(hedge),
        "base_rate": float(b_rate),
        "stress_rate": float(s_rate),
        "base_value": d_to_float(base_value),
        "stress_value": d_to_float(stress_value),
        "absolute_difference": d_to_float(abs_diff),
        "percentage_difference": float(pct_diff),
        "unhedged_impact": d_to_float(unhedged_impact),
        "direction": "unfavorable" if abs_diff > 0 else ("favorable" if abs_diff < 0 else "neutral"),
        "sensitivity_ladder": ladder,
        "formula": f"Converted Value = Exposure ({base_currency}) × Rate ({quote_currency}/{base_currency})",
        "is_synthetic_rate": True,
        "disclaimer": "Illustrative synthetic exchange rates only — NOT live market quotations.",
    }


def convert_currency(
    amount: Decimal | float | str,
    from_currency: str,
    to_currency: str,
    rate: Decimal | float | str,
) -> Dict[str, Any]:
    amt = round_money(amount)
    r = to_decimal(rate)
    if r <= 0:
        raise ValueError("Conversion rate must be strictly positive.")
    converted = round_money(amt * r)
    return {
        "from_currency": from_currency.upper(),
        "to_currency": to_currency.upper(),
        "input_amount": d_to_float(amt),
        "rate": float(r),
        "converted_amount": d_to_float(converted),
        "is_synthetic_rate": True,
    }
