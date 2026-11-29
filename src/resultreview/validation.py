from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

MAX_FILE_BYTES = 8 * 1024 * 1024
MAX_VALUE_DIGITS = 60
MIN_VALUE_EXPONENT = -200
MAX_VALUE_ADJUSTED = 150
DECIMAL_PATTERN = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
FILE_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,119}")
RESERVED_NAMES = {"AUX", "CON", "NUL", "PRN"} | {
    prefix + str(index) for prefix in ("COM", "LPT") for index in range(1, 10)
}


class InputError(ValueError):
    """An input does not satisfy the comparison contract."""


def record(value: Any, name: str, *, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict:
    if not isinstance(value, dict):
        raise InputError(f"{name} must be an object.")
    missing = sorted(set(required) - value.keys())
    if missing:
        raise InputError(f"{name} is missing {', '.join(missing)}.")
    extra = sorted(value.keys() - set(required + optional))
    if extra:
        raise InputError(f"{name} has unknown fields {', '.join(extra)}.")
    return value


def label(value: Any, name: str, *, limit: int = 160) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise InputError(f"{name} must be nonempty text of at most {limit} characters.")
    if any(ord(character) < 32 or 127 <= ord(character) <= 159 or 0xD800 <= ord(character) <= 0xDFFF for character in value):
        raise InputError(f"{name} contains unsupported characters.")
    return value


def relative_file(value: Any, name: str) -> str:
    relative = label(value, name, limit=256)
    for part in relative.split("/"):
        if not FILE_PART.fullmatch(part) or part.endswith(".") or part.split(".")[0].upper() in RESERVED_NAMES:
            raise InputError(f"{name} must use a portable relative file path.")
    return relative


def decimal_value(value: Any, name: str, *, text_allowed: bool = False) -> Decimal:
    if isinstance(value, str) and text_allowed:
        value = value.strip()
        if len(value) > 120 or not DECIMAL_PATTERN.fullmatch(value):
            raise InputError(f"{name} must be a finite decimal.")
        try:
            value = Decimal(value)
        except InvalidOperation as exc:
            raise InputError(f"{name} must be a finite decimal.") from exc
    elif type(value) is int:
        value = Decimal(value)
    if not isinstance(value, Decimal) or not value.is_finite():
        raise InputError(f"{name} must be a finite decimal.")
    if (
        len(value.as_tuple().digits) > MAX_VALUE_DIGITS
        or value.as_tuple().exponent < MIN_VALUE_EXPONENT
        or value.adjusted() > MAX_VALUE_ADJUSTED
    ):
        raise InputError(f"{name} is outside the supported decimal range.")
    return value


def read_limited(path: Path, name: str, limit: int = MAX_FILE_BYTES) -> bytes:
    try:
        if not path.is_file():
            raise InputError(f"{name} is missing or is not a regular file.")
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
    except OSError as exc:
        raise InputError(f"{name} could not be read.") from exc
    if len(data) > limit:
        raise InputError(f"{name} exceeds the {limit:,}-byte limit.")
    return data


def utf8(data: bytes, name: str) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise InputError(f"{name} must be UTF-8 text.") from exc


def parse_json(data: bytes, name: str) -> Any:
    def unique(pairs: list[tuple[str, Any]]) -> dict:
        values = {}
        for key, value in pairs:
            if key in values:
                raise InputError(f"{name} contains a duplicate JSON key.")
            values[key] = value
        return values

    def reject_constant(value: str) -> None:
        raise InputError(f"{name} contains nonfinite JSON value {value}.")

    text = utf8(data, name)
    try:
        return json.loads(
            text, object_pairs_hook=unique, parse_float=Decimal, parse_constant=reject_constant,
        )
    except InputError:
        raise
    except (ValueError, RecursionError, InvalidOperation) as exc:
        raise InputError(f"{name} is not valid JSON: {exc}") from exc
