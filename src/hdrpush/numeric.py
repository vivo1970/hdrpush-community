"""Decimal input and display for HDRpush."""

import math


def parse_float_safe(text: str) -> float:
    """Parse a finite number entered with a comma or a point."""
    value = float(text.strip().replace(",", "."))
    if not math.isfinite(value):
        raise ValueError("Expected a finite number")
    return value


def format_float(value: float, spec: str = "") -> str:
    """Format a number with a decimal comma and no grouping separators."""
    return format(value, spec).replace(".", ",")
