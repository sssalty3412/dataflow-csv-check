import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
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

    def test_min_rows(self):
        header = "id,date,price,active\n"
        self.assertTrue(self.validate(header)["valid"])
        self.schema.write_text(json.dumps(dict(CONTRACT, min_rows=1)), encoding="utf-8")
        report = self.validate(header + "\n\n")
        self.assertEqual(report["rows_checked"], 0)
        self.assertEqual(report["errors"][0]["code"], "too_few_rows")
        self.assertTrue(self.validate(header + "\n1,,0,true\n")["valid"])

        self.csv.write_text(header, encoding="utf-8")
        with redirect_stdout(StringIO()) as output:
            status = main([str(self.csv), str(self.schema), "--limit", "0", "--json"])
        self.assertEqual(status, 1)
        report = json.loads(output.getvalue())
        self.assertFalse(report["valid"])
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["errors_omitted"], 1)

    def test_invalid_min_rows(self):
        for value in (-1, 1.5, True, False, "1", None):
            with self.subTest(value=value):
                self.schema.write_text(json.dumps(dict(CONTRACT, min_rows=value)), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "min_rows"):
                    load_contract(self.schema)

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

    def test_windows_1252_csv_keeps_utf8_contract(self):
        contract = {"columns": {"name": {"choices": ["Renée O’Neil"]}}}
        self.schema.write_text(json.dumps(contract, ensure_ascii=False), encoding="utf-8")
        self.csv.write_bytes("name\r\nRenée O’Neil\r\n".encode("cp1252"))
        stdout = StringIO()
        with redirect_stdout(stdout):
            status = main([str(self.csv), str(self.schema), "--encoding", "windows-1252", "--json"])
        self.assertEqual(status, 0)
        report = json.loads(stdout.getvalue())
        self.assertTrue(report["valid"])
        self.assertEqual(report["rows_checked"], 1)

    def test_utf16_csv_with_delimiter(self):
        self.csv.write_bytes("id;date;price;active\r\n1;2024-01-01;3;TRUE\r\n".encode("utf-16"))
        report = check(self.csv, load_contract(self.schema), delimiter=";", encoding="utf-16")
        self.assertTrue(report["valid"])
        self.assertEqual(report["rows_checked"], 1)

    def test_encoding_errors_are_input_errors(self):
        self.csv.write_bytes(b"name\n\xff\n")
        for encoding in ("not-a-csv-encoding", "utf-8"):
            with self.subTest(encoding=encoding):
                stdout, stderr = StringIO(), StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    status = main([str(self.csv), str(self.schema), "--encoding", encoding, "--json"])
                self.assertEqual(status, 2)
                self.assertEqual(stdout.getvalue(), "")
                self.assertIn(encoding, stderr.getvalue())
                self.assertEqual(len(stderr.getvalue().splitlines()), 1)

    def test_limit_without_loss(self):
        report = self.validate("id,date,price,active\n,bad,bad,bad\n", limit=1)
        self.assertEqual(len(report["errors"]), 1)
        self.assertEqual(report["errors_omitted"], 3)

    def test_empty_file(self):
        self.assertEqual(self.validate("")["errors"][0]["code"], "missing_header")

    def test_valid_quoted_fields(self):
        for quoted, expected in [
            ('"red,blue"', "red,blue"),
            ('"say ""hello"""', 'say "hello"'),
            ('"first\nsecond"', "first\nsecond"),
        ]:
            with self.subTest(quoted=quoted):
                contract = {"columns": {
                    "label": {"nonempty": True, "choices": [expected]},
                    "id": {"type": "integer", "nonempty": True},
                }}
                self.schema.write_text(json.dumps(contract), encoding="utf-8")
                self.csv.write_text(f"label,id\n{quoted},1\n", encoding="utf-8", newline="")
                report = check(self.csv, load_contract(self.schema))
                self.assertTrue(report["valid"], report["errors"])
                self.assertEqual(report["rows_checked"], 1)

    def test_error_lines_in_and_after_multiline_record(self):
        report = self.validate(
            "id,date,price,active\n"
            '1,,"bad\nprice",true\n'
            ",,2,false\n"
        )
        self.assertEqual(report["rows_checked"], 2)
        self.assertEqual(
            [(e["line"], e["column"], e["code"]) for e in report["errors"]],
            [(3, "price", "invalid_type"), (4, "id", "empty")],
        )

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

    def test_invalid_cli_delimiters(self):
        self.csv.write_text("id,date,price,active\n1,,0,true\n", encoding="utf-8")
        for delimiter in ("", ";;", '"', "\n", "\r", "\r\n"):
            with self.subTest(delimiter=delimiter):
                stdout, stderr = StringIO(), StringIO()
                with redirect_stdout(stdout), redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as exc:
                        main([str(self.csv), str(self.schema), "--delimiter", delimiter])
                self.assertEqual(exc.exception.code, 2)
                self.assertEqual(stdout.getvalue(), "")
                self.assertIn("delimiter must be a single non-newline, nonquote character",
                              stderr.getvalue())

    def test_negative_cli_limit(self):
        self.csv.write_text("id,date,price,active\n1,,0,true\n", encoding="utf-8")
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as exc:
                main([str(self.csv), str(self.schema), "--limit", "-1"])
        self.assertEqual(exc.exception.code, 2)
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("limit must be nonnegative", stderr.getvalue())

    def test_valid_cli_delimiter(self):
        self.csv.write_text("id;date;price;active\n1;;0;true\n", encoding="utf-8")
        stdout, stderr = StringIO(), StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            status = main([str(self.csv), str(self.schema), "--delimiter", ";", "--json"])
        self.assertEqual(status, 0)
        self.assertEqual(stderr.getvalue(), "")
        report = json.loads(stdout.getvalue())
        self.assertTrue(report["valid"])
        self.assertEqual(report["rows_checked"], 1)
        self.assertEqual(report["error_count"], 0)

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
