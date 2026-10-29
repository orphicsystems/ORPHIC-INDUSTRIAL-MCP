"""JSON ingress that refuses nonfinite numbers and silent nonzero underflow.

Ordinary JSON integers/floats retain their existing types. This is not a general
arbitrary-precision representation: it prevents an unrepresentable numeric token
from becoming an apparently exact zero before domain validation can inspect it.
"""
from decimal import Decimal, InvalidOperation
import json
import math


def finite_float(token):
    try:
        value = float(token)
        if not math.isfinite(value) or value == 0 and Decimal(token) != 0:
            raise ValueError('JSON number exceeds the representable finite numeric domain')
        return value
    except (OverflowError, InvalidOperation) as exc:
        raise ValueError('JSON number exceeds the representable finite numeric domain') from exc


def _constant(_):
    raise ValueError('Nonfinite JSON number')


def loads_finite_json(content):
    return json.loads(content, parse_float=finite_float, parse_constant=_constant)
