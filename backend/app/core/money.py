from decimal import Decimal, ROUND_HALF_UP
from typing import Union

MONEY_QUANT = Decimal("0.01")
RATE_QUANT = Decimal("0.000001")


def to_decimal(value: Union[Decimal, int, float, str]) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, str)):
        return Decimal(str(value))
    return Decimal(str(value))


def round_money(value: Union[Decimal, int, float, str]) -> Decimal:
    return to_decimal(value).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def round_rate(value: Union[Decimal, int, float, str]) -> Decimal:
    return to_decimal(value).quantize(RATE_QUANT, rounding=ROUND_HALF_UP)


def d_to_float(value: Union[Decimal, int, float, str, None]) -> float:
    if value is None:
        return 0.0
    return float(round_money(value))
