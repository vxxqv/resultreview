import csv
import io
import json
import unittest
from decimal import Decimal

from resultreview.compare import Comparison, Finding
from resultreview.measurements import findings_csv


class EvidenceTests(unittest.TestCase):
    def test_fields_preserve_precision_and_guard_formula_prefixes(self):
        value = Decimal("-0.00012345678912345678")
        item = Finding("id", "@name", " +cost", "sheet.csv", ("X,\nY", "=a"), value, None,
                       None, None, None, "removed")
        data = findings_csv(Comparison(findings=[item], errors=["=error"]))
        row, error = csv.DictReader(io.StringIO(data.decode("utf-8")))
        self.assertEqual(json.loads(row["key_json"]), list(item.key))
        self.assertEqual(row["before"], str(value))
        self.assertEqual(row["after"], "")
        self.assertEqual(row["label"], "' +cost")
        self.assertEqual(row["group"], "'@name")
        self.assertEqual(error["error"], "'=error")
        self.assertEqual(error["status"], "error")
        self.assertEqual(row["verdict"], "incomparable")
