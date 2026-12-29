"""JUnit test evidence for numeric comparisons."""

import json
import re
from collections import Counter
from xml.etree import ElementTree as ET

from .compare import Comparison

_INVALID = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def clean(text: str) -> str:
    return _INVALID.sub("\ufffd", text)


def junit_xml(result: Comparison) -> bytes:
    suite = ET.Element("testsuite", name=clean(result.name))
    properties = ET.SubElement(suite, "properties")
    for key, value in (("verdict", result.status), ("policy_sha256", result.policy_sha256)):
        if value:
            ET.SubElement(properties, "property", name=key, value=value)

    seen = Counter()
    for item in result.findings:
        # Encode as a tuple so commas inside keys do not alias adjacent fields.
        identity = json.dumps([item.label, *item.key], ensure_ascii=True)
        seen[item.rule_id, identity] += 1
        occurrence = seen[item.rule_id, identity]
        name = identity if occurrence == 1 else f"{identity} #{occurrence}"
        case = ET.SubElement(suite, "testcase", classname=clean(item.rule_id), name=name)
        if result.errors:
            ET.SubElement(case, "skipped", message="Incomparable runs")
        elif item.status in {"added", "removed"}:
            ET.SubElement(case, "skipped", message=f"Key {item.status}")
        elif item.status == "regression":
            detail = f"{item.before} -> {item.after} (delta {item.delta}, limit {item.limit})"
            ET.SubElement(case, "failure", type="Regression", message=detail).text = clean(item.source)

    for index, message in enumerate(result.errors, 1):
        case = ET.SubElement(suite, "testcase", classname="ResultReview", name=f"Input check {index}")
        ET.SubElement(case, "error", type="Incomparable", message=clean(message))
    for count, tag in (("tests", "testcase"), ("failures", "failure"), ("errors", "error"), ("skipped", "skipped")):
        suite.set(count, str(sum(1 for _ in suite.iter(tag))))
    ET.indent(suite)
    return ET.tostring(suite, encoding="utf-8", xml_declaration=True) + b"\n"
