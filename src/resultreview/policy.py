from __future__ import annotations

import hashlib
import re
import tomllib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from .validation import InputError, decimal_value, label, read_limited, record, relative_file, utf8

IDENTIFIER = re.compile(r"[a-z][a-z0-9-]{0,63}")


@dataclass(frozen=True)
class Threshold:
    unit: str
    direction: str
    kind: str
    value: Decimal


@dataclass(frozen=True)
class MetricRule:
    id: str
    label: str
    file: str
    path: tuple[str | int, ...]
    threshold: Threshold


@dataclass(frozen=True)
class ColumnRule:
    name: str
    label: str
    threshold: Threshold


@dataclass(frozen=True)
class TableRule:
    id: str
    label: str
    file: str
    keys: tuple[str, ...]
    key_changes: str
    columns: tuple[ColumnRule, ...]
    minimum_shared_fraction: Decimal | None = None


@dataclass(frozen=True)
class PlotRule:
    id: str
    label: str
    file: str


@dataclass(frozen=True)
class Policy:
    name: str
    sha256: str
    metrics: tuple[MetricRule, ...]
    tables: tuple[TableRule, ...]
    plots: tuple[PlotRule, ...]


def choice(value: Any, name: str, options: tuple[str, ...]) -> str:
    if value not in options:
        raise InputError(f"{name} must be one of {', '.join(options)}.")
    return value


def items(value: Any, name: str, maximum: int) -> list:
    if not isinstance(value, list) or len(value) > maximum:
        raise InputError(f"{name} must be a list with at most {maximum} entries.")
    return value


def descriptor(value: dict, name: str) -> tuple[str, str, str]:
    identifier = label(value["id"], f"{name}.id", limit=64)
    if not IDENTIFIER.fullmatch(identifier):
        raise InputError(f"{name}.id must be lowercase, with letters, numbers, or hyphens.")
    return identifier, label(value["label"], f"{name}.label"), relative_file(value["file"], f"{name}.file")


def threshold(value: Any, name: str) -> Threshold:
    value = record(value, name, required=("unit", "direction", "kind", "value"))
    unit = choice(value["unit"], f"{name}.unit", ("number", "rate", "seconds", "milliseconds"))
    direction = choice(value["direction"], f"{name}.direction", ("higher", "lower", "either"))
    kind = choice(value["kind"], f"{name}.kind", ("absolute", "relative"))
    amount = decimal_value(value["value"], f"{name}.value")
    if amount < 0:
        raise InputError(f"{name}.value must be nonnegative.")
    return Threshold(unit, direction, kind, amount)


def parse_metric(value: Any, index: int) -> MetricRule:
    name = f"metrics[{index}]"
    value = record(value, name, required=("id", "label", "file", "path", "threshold"))
    path = items(value["path"], f"{name}.path", 24)
    for part in path:
        if type(part) is int and 0 <= part <= 100_000:
            continue
        label(part, f"{name}.path component")
    return MetricRule(*descriptor(value, name), tuple(path), threshold(value["threshold"], f"{name}.threshold"))


def parse_table(value: Any, index: int) -> TableRule:
    name = f"tables[{index}]"
    value = record(
        value, name, required=("id", "label", "file", "keys", "columns"),
        optional=("key_changes", "minimum_shared_fraction"),
    )
    keys = tuple(label(item, f"{name}.key") for item in items(value["keys"], f"{name}.keys", 8))
    if not keys or len(keys) != len(set(keys)):
        raise InputError(f"{name}.keys must contain one or more distinct columns.")
    columns = []
    for raw in items(value["columns"], f"{name}.columns", 16):
        field = record(raw, f"{name}.column", required=("name", "label", "threshold"))
        column_name = label(field["name"], f"{name}.column.name")
        columns.append(ColumnRule(
            column_name, label(field["label"], f"{name}.column.label"),
            threshold(field["threshold"], f"{name}.{column_name}.threshold"),
        ))
    used = set(keys) | {column.name for column in columns}
    if not columns or len(used) != len(keys) + len(columns):
        raise InputError(f"{name} must select distinct key and measured columns.")
    key_changes = choice(value.get("key_changes", "reject"), f"{name}.key_changes", ("reject", "allow"))
    minimum_shared_fraction = None
    if "minimum_shared_fraction" in value:
        field_name = f"{name}.minimum_shared_fraction"
        minimum_shared_fraction = decimal_value(value["minimum_shared_fraction"], field_name)
        if not 0 <= minimum_shared_fraction <= 1:
            raise InputError(f"{field_name} must be between 0 and 1.")
    return TableRule(*descriptor(value, name), keys, key_changes, tuple(columns), minimum_shared_fraction)


def parse_plot(value: Any, index: int) -> PlotRule:
    name = f"plots[{index}]"
    parsed = record(value, name, required=("id", "label", "file"))
    plot = PlotRule(*descriptor(parsed, name))
    if not plot.file.casefold().endswith(".png"):
        raise InputError(f"{name}.file must be a PNG.")
    return plot


def load_policy(path: Path) -> Policy:
    data = read_limited(path, "Comparison policy", 64 * 1024)
    try:
        value = tomllib.loads(utf8(data, "Comparison policy"), parse_float=Decimal)
    except (ValueError, RecursionError, ArithmeticError) as exc:
        raise InputError(f"Comparison policy could not be parsed: {exc}") from exc
    fields = record(value, "Comparison policy", required=("version", "name"), optional=("metrics", "tables", "plots"))
    if type(fields["version"]) is not int or fields["version"] != 1:
        raise InputError("Comparison policy version must be 1.")
    metrics = tuple(parse_metric(raw, index) for index, raw in enumerate(items(fields.get("metrics", []), "metrics", 32)))
    tables = tuple(parse_table(raw, index) for index, raw in enumerate(items(fields.get("tables", []), "tables", 16)))
    plots = tuple(parse_plot(raw, index) for index, raw in enumerate(items(fields.get("plots", []), "plots", 4)))
    all_rules = metrics + tables + plots
    if not metrics and not tables:
        raise InputError("Comparison policy must define a metric or table.")
    if len({rule.id for rule in all_rules}) != len(all_rules):
        raise InputError("Comparison rule IDs must be unique.")
    return Policy(label(fields["name"], "Policy name"), hashlib.sha256(data).hexdigest(), metrics, tables, plots)
