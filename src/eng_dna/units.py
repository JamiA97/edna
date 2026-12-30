"""Small explicit unit vocabulary with rational scales and dimension vectors."""

import math
import re
from dataclasses import dataclass
from fractions import Fraction

from .schemas import Problem


@dataclass(frozen=True)
class Unit:
    """Map a reading x to base units via x * scale + offset."""

    dimensions: tuple[int, ...]
    scale: Fraction = Fraction(1)
    offset: Fraction = Fraction(0)


BASE = ("kg", "m", "s", "K", "A", "mol", "cd", "rad")
UNITS = {"1": Unit((0,) * len(BASE))}
for index, symbol in enumerate(BASE):
    UNITS[symbol] = Unit(tuple(int(i == index) for i in range(len(BASE))))


def parse(text: str) -> Unit:
    """Parse explicit products and quotients, with small integer exponents."""
    if not isinstance(text, str) or not text.strip() or len(text) > 128:
        raise ValueError("Supply a unit symbol or 1 for a dimensionless value")
    text = text.strip().replace("·", "*")
    if text in UNITS:
        return UNITS[text]
    dims = [0] * len(BASE)
    scale = Fraction(1)
    sign = 1
    for part in re.split(r"([*/])", text):
        part = part.strip()
        if part in ("*", "/"):
            sign = 1 if part == "*" else -1
            continue
        match = re.fullmatch(r"([^\s^]+)(?:\^(-?[0-9]{1,2}))?", part)
        if not match or match[1] not in UNITS:
            raise Problem("UNKNOWN_UNIT", f"Unsupported unit {text!r}. See units list.")
        u = UNITS[match[1]]
        power = sign * int(match[2] or 1)
        if u.offset or not 1 <= abs(power) <= 12:
            raise ValueError(
                "Use standalone absolute temperature units and powers of 1 to 12"
            )
        dims = [d + power * v for d, v in zip(dims, u.dimensions)]
        scale *= u.scale**power
    return Unit(tuple(dims), scale)


def _define(symbol, expression, factor="1", offset="0"):
    unit = parse(expression)
    UNITS[symbol] = Unit(
        unit.dimensions, unit.scale * Fraction(factor), Fraction(offset)
    )


for name, expression in {
    "Hz": "1/s",
    "N": "kg*m/s^2",
    "Pa": "N/m^2",
    "J": "N*m",
    "W": "J/s",
    "V": "W/A",
    "C": "A*s",
    "ohm": "V/A",
    "m2": "m^2",
    "m3": "m^3",
    "points": "1",
}.items():
    _define(name, expression)
for name, expression, factor in (
    ("g", "kg", "0.001"),
    ("mg", "kg", "0.000001"),
    ("t", "kg", "1000"),
    ("mm", "m", "0.001"),
    ("cm", "m", "0.01"),
    ("km", "m", "1000"),
    ("um", "m", "0.000001"),
    ("in", "m", "0.0254"),
    ("ft", "m", "0.3048"),
    ("lb", "kg", "0.45359237"),
    ("L", "m^3", "0.001"),
    ("mL", "m^3", "0.000001"),
    ("min", "s", "60"),
    ("h", "s", "3600"),
    ("ms", "s", "0.001"),
    ("bar", "Pa", "100000"),
    ("mbar", "Pa", "100"),
    ("atm", "Pa", "101325"),
    ("psi", "Pa", "6894.757293168"),
    ("%", "1", "0.01"),
    ("ppm", "1", "0.000001"),
    ("rpm", "Hz", "1/60"),
    ("deg", "rad", str(math.pi / 180)),
):
    _define(name, expression, factor)
for symbol in ("Pa", "N", "W", "J", "V", "Hz"):
    for prefix, scale in (("k", "1000"), ("M", "1000000"), ("G", "1000000000")):
        _define(prefix + symbol, symbol, scale)
_define("degC", "K", "1", "273.15")
_define("degF", "K", "5/9", "45967/180")
UNITS["°C"] = UNITS["degC"]
UNITS["°F"] = UNITS["degF"]
UNITS["µm"] = UNITS["um"]


def number(value: int | float) -> Fraction:
    """Preserve decimal boundaries when testing engineering thresholds."""
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Expected a finite number")
    return Fraction(str(value))


def convert(value: Fraction, source: str, target: str) -> Fraction:
    """Convert a quantity, rejecting dimension mismatches."""
    a, b = parse(source), parse(target)
    if a.dimensions != b.dimensions:
        raise Problem("DIMENSION_MISMATCH", f"Cannot convert {source} to {target}")
    return (value * a.scale + a.offset - b.offset) / b.scale


def _describe(symbol):
    u = parse(symbol)
    return {
        "unit": symbol,
        "dimensions": {k: v for k, v in zip(BASE, u.dimensions) if v},
        "scale": float(u.scale),
        "offset": float(u.offset),
    }


def query(name: str, args: dict) -> dict:
    """Serve unit discovery, compatibility and conversion without a study."""
    if name == "units list":
        return {"items": [_describe(k) for k in sorted(UNITS)]}
    source, target = args["unit"], args["to"]
    if name == "units check":
        return {
            "source": _describe(source),
            "target": _describe(target),
            "compatible": parse(source).dimensions == parse(target).dimensions,
        }
    result = convert(number(args["value"]), source, target)
    return {"source": args, "value": float(result), "unit": target}
