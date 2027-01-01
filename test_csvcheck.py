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

    def test_numeric_bounds_and_choices(self):
        schema = {"columns": {"amount": {"type": "number", "min": "0.10", "max": 10},
                              "status": {"choices": ["open", "closed"]}}}
        self.schema.write_text(json.dumps(schema))
        report = self.validate("amount,status\n0.09,open\n10.01,closed\n5,unknown\n0.10,open\n10,closed\n")
        self.assertEqual([item["code"] for item in report["errors"]],
                         ["below_min", "above_max", "invalid_choice"])

    def test_integer_bound(self):
        self.schema.write_text('{"columns":{"x":{"type":"integer","min":1,"max":2}}}')
        self.assertEqual(self.validate("x\n0\n2\n3\n")["error_count"], 2)

    def test_unquoted_decimal_bound_keeps_its_precision(self):
        bound = "0.1234567890123456789"
        self.schema.write_text('{"columns": {"x": {"type": "number", "min": %s}}}' % bound)
        self.assertTrue(self.validate("x\n%s\n" % bound)["valid"])
        report = self.validate("x\n0.1234567890123456788\n")
        self.assertEqual([item["code"] for item in report["errors"]], ["below_min"])

    def test_quoted_decimal_bound_keeps_its_precision(self):
        bound = "0.1234567890123456789"
        self.schema.write_text('{"columns": {"x": {"type": "number", "max": "%s"}}}' % bound)
        self.assertTrue(self.validate("x\n%s\n" % bound)["valid"])
        report = self.validate("x\n0.1234567890123456790\n")
        self.assertEqual([item["code"] for item in report["errors"]], ["above_max"])

    def test_duplicate_json_property(self):
        self.schema.write_text('{"columns":{"x":{"type":"integer","type":"text"}}}')
        with self.assertRaisesRegex(ValueError, "duplicate contract property"):
            load_contract(self.schema)

    def test_invalid_constraints(self):
        for rule in [{"type": "text", "min": 1}, {"type": "number", "min": "NaN"},
                     {"type": "number", "min": 4, "max": 1}, {"choices": ["x", "x"]},
                     {"choices": [1]}, {"choices": [" x"]}]:
            with self.subTest(rule=rule):
                self.schema.write_text(json.dumps({"columns": {"x": rule}}))
                with self.assertRaises(ValueError):
                    load_contract(self.schema)

    def test_optional_constraints_skip_empty(self):
        self.schema.write_text('{"columns":{"x":{"type":"number","min":0},"y":{"choices":["yes"]}}}')
        self.assertTrue(self.validate("x,y\n,\n")["valid"])

    def test_version_flag(self):
        with self.assertRaises(SystemExit) as exc:
            main(["--version"])
        self.assertEqual(exc.exception.code, 0)

    def test_exit_codes(self):
        self.validate("id,date,price,active\n1,2024-01-01,1,true\n")
        self.assertEqual(main([str(self.csv), str(self.schema)]), 0)
        self.csv.write_text("id,date,price,active\n,bad,1,true\n")
        self.assertEqual(main([str(self.csv), str(self.schema), "--json"]), 1)
        self.assertEqual(main([str(self.dir / "absent"), str(self.schema)]), 2)

if __name__ == "__main__":
    unittest.main()
