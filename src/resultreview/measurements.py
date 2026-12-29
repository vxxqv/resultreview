"""Flat UTF-8 evidence, including partial results and input diagnostics."""

import csv
import io
import json

from .compare import Comparison


def cell(text: str) -> str:
    if text.startswith(("\t", "\n", "\r")) or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def findings_csv(result: Comparison) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow([
        "verdict", "policy_sha256", "rule_id", "group", "label", "source", "key_json",
        "unit", "direction", "before", "after", "delta", "limit", "status", "error",
    ])
    prefix = [result.status, result.policy_sha256]
    for item in result.findings:
        threshold = item.threshold
        writer.writerow([
            *prefix, cell(item.rule_id), cell(item.group), cell(item.label), cell(item.source),
            json.dumps(item.key, ensure_ascii=False), threshold.unit if threshold else None,
            threshold.direction if threshold else None, item.before, item.after, item.delta,
            item.limit, item.status, "",
        ])
    for error in result.errors:
        writer.writerow([*prefix, *([""] * 11), "error", cell(error)])
    return stream.getvalue().encode("utf-8")
