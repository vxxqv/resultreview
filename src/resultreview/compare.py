from __future__ import annotations

from dataclasses import asdict, dataclass, field
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any, Callable, TypeVar

from .artifacts import Bundle, Image, Provenance
from .policy import MetricRule, TableRule, Threshold, load_policy
from .validation import InputError, decimal_value

MAX_FINDINGS = 10_000
DECIMAL_PRECISION = 512
T = TypeVar("T")


@dataclass(frozen=True)
class Finding:
    rule_id: str
    group: str
    label: str
    source: str
    key: tuple[str, ...]
    before: Decimal | None
    after: Decimal | None
    delta: Decimal | None
    limit: Decimal | None
    threshold: Threshold | None
    status: str

    def export(self) -> dict[str, Any]:
        result = asdict(self)
        result["key"] = list(self.key)
        for key in ("before", "after", "delta", "limit"):
            value = result[key]
            result[key] = str(value) if value is not None else None
        if self.threshold:
            result["threshold"]["value"] = str(self.threshold.value)
        return result


@dataclass(frozen=True)
class Plot:
    rule_id: str
    label: str
    source: str
    before: Image
    after: Image

    @property
    def changed(self) -> bool:
        return self.before.sha256 != self.after.sha256

    def export(self) -> dict[str, Any]:
        def image(value: Image) -> dict[str, Any]:
            return {"sha256": value.sha256, "width": value.width, "height": value.height}

        return {
            "rule_id": self.rule_id, "label": self.label, "source": self.source, "changed": self.changed,
            "before": image(self.before), "after": image(self.after),
        }


@dataclass
class Comparison:
    name: str = "Run comparison"
    policy_sha256: str | None = None
    baseline: Provenance | None = None
    candidate: Provenance | None = None
    findings: list[Finding] = field(default_factory=list)
    plots: list[Plot] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if self.errors:
            return "incomparable"
        if any(finding.status == "regression" for finding in self.findings):
            return "regression"
        return "passed"

    @property
    def exit_code(self) -> int:
        return {"passed": 0, "regression": 1, "incomparable": 2}[self.status]

    def export(self) -> dict[str, Any]:
        return {
            "version": 1, "name": self.name, "status": self.status, "exit_code": self.exit_code,
            "policy_sha256": self.policy_sha256,
            "baseline": asdict(self.baseline) if self.baseline else None,
            "candidate": asdict(self.candidate) if self.candidate else None,
            "findings": [finding.export() for finding in self.findings],
            "plots": [plot.export() for plot in self.plots],
            "errors": self.errors.copy(),
        }


def checked_value(raw: Any, threshold: Threshold, name: str, *, csv_value: bool = False) -> Decimal:
    value = decimal_value(raw, name, text_allowed=csv_value)
    if threshold.unit == "rate" and not 0 <= value <= 1:
        raise InputError(f"{name} must be a rate between 0 and 1.")
    return value


def outcome(before: Decimal, after: Decimal, threshold: Threshold) -> tuple[str, Decimal, Decimal]:
    with localcontext() as context:
        context.prec = DECIMAL_PRECISION
        delta = after - before
        limit = threshold.value
        if threshold.kind == "relative":
            limit *= abs(before)
        if threshold.direction == "either":
            harm = abs(delta)
        else:
            harm = -delta if threshold.direction == "higher" else delta
        if harm > limit:
            status = "regression"
        elif not delta:
            status = "unchanged"
        elif harm < 0:
            status = "improved"
        else:
            status = "within-tolerance"
    return status, delta, limit


def read_side(side: str, reader: Callable[[], T]) -> T:
    try:
        return reader()
    except InputError as exc:
        raise InputError(f"{side} · {exc}") from exc


def compare_metric(baseline: Bundle, candidate: Bundle, rule: MetricRule) -> Finding:
    before = read_side("Baseline", lambda: checked_value(
        baseline.metric(rule.file, rule.path), rule.threshold, rule.label,
    ))
    after = read_side("Candidate", lambda: checked_value(
        candidate.metric(rule.file, rule.path), rule.threshold, rule.label,
    ))
    status, delta, limit = outcome(before, after, rule.threshold)
    return Finding(rule.id, "Metrics", rule.label, rule.file, (), before, after, delta, limit, rule.threshold, status)


def compare_table(
    baseline: Bundle, candidate: Bundle, rule: TableRule, capacity: int,
) -> tuple[list[Finding], list[str]]:
    before = read_side("Baseline", lambda: baseline.table(rule))
    after = read_side("Candidate", lambda: candidate.table(rule))
    keys = before.keys() | after.keys()
    if len(keys) * len(rule.columns) > capacity:
        raise InputError(f"{rule.label} exceeds the limit of {MAX_FINDINGS:,} combined findings.")

    # Validate both sides before publishing any findings from this table.
    def measurements(rows: dict, side: str) -> dict:
        return {
            key: [
                checked_value(row[column.name], column.threshold, f"{side} {key!r} · {column.label}", csv_value=True)
                for column in rule.columns
            ]
            for key, row in rows.items()
        }

    left = measurements(before, "Baseline")
    right = measurements(after, "Candidate")
    results = []
    for key in sorted(keys):
        for index, column in enumerate(rule.columns):
            old = left[key][index] if key in left else None
            new = right[key][index] if key in right else None
            if old is None or new is None:
                verdict, delta, limit = ("added" if old is None else "removed"), None, None
            else:
                verdict, delta, limit = outcome(old, new, column.threshold)
            results.append(Finding(
                rule.id, rule.label, column.label, rule.file, key, old, new, delta, limit, column.threshold, verdict,
            ))
    removed, added = len(left.keys() - right.keys()), len(right.keys() - left.keys())
    errors = []
    if rule.key_changes == "reject" and (removed or added):
        errors.append(f"{rule.label} requires matching row keys. Found {added} added and {removed} removed.")
    minimum = rule.minimum_shared_fraction
    if minimum is not None:
        shared = len(left) - removed
        numerator, denominator = minimum.as_integer_ratio()
        # The larger denominator requires both tables to meet the same fraction.
        if shared * denominator < numerator * max(len(left), len(right), 1):
            with localcontext() as context:
                context.prec = DECIMAL_PRECISION
                baseline_pct = Decimal(100 * shared) / max(len(left), 1)
                candidate_pct = Decimal(100 * shared) / max(len(right), 1)
                required_pct = format((minimum * 100).normalize(), "f")
            errors.append(
                f"{rule.label} requires at least {required_pct}% shared row keys on each side. "
                f"Found {shared} of {len(left)} baseline keys ({baseline_pct:.2f}%) and "
                f"{shared} of {len(right)} candidate keys ({candidate_pct:.2f}%). Observed percentages are rounded."
            )
    return results, errors


def compare_paths(baseline_path: Path, candidate_path: Path, policy_path: Path) -> Comparison:
    result = Comparison()
    try:
        policy = load_policy(policy_path)
    except InputError as exc:
        result.errors.append(str(exc))
        return result
    result.name = policy.name
    result.policy_sha256 = policy.sha256

    sides = {}
    for name, path in (("Baseline", baseline_path), ("Candidate", candidate_path)):
        try:
            sides[name] = Bundle(path)
        except InputError as exc:
            result.errors.append(f"{name} · {exc}")
    result.baseline = sides["Baseline"].provenance if "Baseline" in sides else None
    result.candidate = sides["Candidate"].provenance if "Candidate" in sides else None
    if result.baseline is None or result.candidate is None:
        return result
    for field_name in ("dataset", "evaluation"):
        old = getattr(result.baseline, field_name)
        new = getattr(result.candidate, field_name)
        if old != new:
            result.errors.append(f"Runs declare different {field_name} identifiers. Baseline uses {old!r} and candidate uses {new!r}.")
    if result.errors:
        return result
    baseline, candidate = sides["Baseline"], sides["Candidate"]
    for metric in policy.metrics:
        try:
            result.findings.append(compare_metric(baseline, candidate, metric))
        except InputError as exc:
            result.errors.append(f"{metric.label} · {exc}")
    for table in policy.tables:
        try:
            findings, errors = compare_table(baseline, candidate, table, MAX_FINDINGS - len(result.findings))
            result.findings.extend(findings)
            result.errors.extend(errors)
        except InputError as exc:
            result.errors.append(f"{table.label} · {exc}")
    for plot in policy.plots:
        try:
            before = read_side("Baseline", lambda: baseline.png(plot.file))
            after = read_side("Candidate", lambda: candidate.png(plot.file))
            result.plots.append(Plot(plot.id, plot.label, plot.file, before, after))
        except InputError as exc:
            result.errors.append(f"{plot.label} · {exc}")
    if not result.errors and not any(finding.delta is not None for finding in result.findings):
        result.errors.append("The policy produced no paired numerical measurements across the two runs.")
    return result
