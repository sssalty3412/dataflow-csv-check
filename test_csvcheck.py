import json
import tempfile
import unittest
from pathlib import Path
from csvcheck import check, load_contract, main

CONTRACT = {"allow_extra": False, "columns": {
    "id": {"type": "integer", "nonempty": True, "unique": True},
    "date": {"type": "date"},
    "price": {"type": "number"},
    "active": {"type": "boolean"}
}}

class CSVCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.dir = Path(self.temp.name)
        self.csv = self.dir / "data.csv"
        self.schema = self.dir / "contract.json"
        self.schema.write_text(json.dumps(CONTRACT), encoding="utf-8")
        self.addCleanup(self.temp.cleanup)

    def validate(self, content, **kwargs):
        self.csv.write_text(content, encoding="utf-8")
        return check(self.csv, load_contract(self.schema), **kwargs)

    def test_valid(self):
        report = self.validate("id,date,price,active\n1,2024-02-29,9.5,true\n2,,0,false\n")
        self.assertTrue(report["valid"])
        self.assertEqual(report["rows_checked"], 2)

    def test_bad_types_and_duplicates(self):
        report = self.validate("id,date,price,active\n1,2024-02-30,NaN,yes\n1,,8,true\n")
        self.assertEqual(report["error_count"], 4)
        self.assertIn("duplicate_value", {e["code"] for e in report["errors"]})

    def test_header_and_width(self):
        report = self.validate("id,id,price,extra\n1,2,3\n")
        self.assertEqual({e["code"] for e in report["errors"]},
                         {"duplicate_header", "missing_column", "extra_column", "row_width"})

    def test_bom_and_delimiter(self):
        report = self.validate("\ufeffid;date;price;active\n1;2024-01-01;3;TRUE\n", delimiter=";")
        self.assertTrue(report["valid"])

    def test_limit_without_loss(self):
        report = self.validate("id,date,price,active\n,bad,bad,bad\n", limit=1)
        self.assertEqual(len(report["errors"]), 1)
        self.assertEqual(report["errors_omitted"], 3)

    def test_empty_file(self):
        self.assertEqual(self.validate("")["errors"][0]["code"], "missing_header")

    def test_invalid_quoting(self):
        self.assertIn("invalid_csv", {e["code"] for e in self.validate('id,date,price,active\n"unterminated')["errors"]})

    def test_invalid_contract(self):
        self.schema.write_text('{"columns":{"x":{"type":"wrong"}}}')
        with self.assertRaises(ValueError):
            load_contract(self.schema)

    def test_exit_codes(self):
        self.validate("id,date,price,active\n1,2024-01-01,1,true\n")
        self.assertEqual(main([str(self.csv), str(self.schema)]), 0)
        self.csv.write_text("id,date,price,active\n,bad,1,true\n")
        self.assertEqual(main([str(self.csv), str(self.schema), "--json"]), 1)
        self.assertEqual(main([str(self.dir / "absent"), str(self.schema)]), 2)

if __name__ == "__main__":
    unittest.main()
