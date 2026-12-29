import unittest
from xml.etree import ElementTree as ET

from resultreview.compare import Comparison, Finding
from resultreview.junit import junit_xml


class DashboardTests(unittest.TestCase):
    def test_distinct_composite_keys_and_mixed_outcomes(self):
        result = Comparison(name="Test <run> & peers")
        for key, state in [(("a,b",), "added"), (("a", "b"), "removed"), (("a", "b"), "unchanged")]:
            result.findings.append(Finding("id", "", "Metric", "", key, None, None, None, None, None, state))
        report = ET.fromstring(junit_xml(result))
        self.assertEqual(report.get("name"), result.name)
        self.assertEqual(report.get("skipped"), "2")
        self.assertEqual(len({c.get("name") for c in report.findall("testcase")}), 3)

    def test_partial_findings_do_not_pass_or_fail_on_input_errors(self):
        item = Finding("id", "", "x", "", (), None, None, None, None, None, "regression")
        report = ET.fromstring(junit_xml(Comparison(findings=[item], errors=["bad\x01", "<input>"])))
        self.assertEqual([report.get(k) for k in ("tests", "skipped", "failures", "errors")], ["3", "1", "0", "2"])
        self.assertEqual(report.find(".//error").get("message"), "bad\ufffd")
