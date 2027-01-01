"""Validate CSV files against simple, local JSON contracts."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

TYPES = {"text", "integer", "number", "date", "boolean"}


def load_contract(path: Path) -> dict:
    with path.open(encoding="utf-8") as stream:
        contract = json.load(stream)
    if not isinstance(contract, dict):
        raise ValueError("contract must be a JSON object")
    if set(contract) - {"columns", "allow_extra"}:
        raise ValueError("unknown contract property")
    columns = contract.get("columns")
    if not isinstance(columns, dict) or not columns:
        raise ValueError("contract needs a nonempty columns object")
    if "allow_extra" in contract and type(contract["allow_extra"]) is not bool:
        raise ValueError("allow_extra must be a boolean")
    for name, rule in columns.items():
        if not name.strip() or not isinstance(rule, dict):
            raise ValueError(f"invalid column rule: {name!r}")
        if set(rule) - {"type", "required", "nonempty", "unique"}:
            raise ValueError(f"unknown property for {name!r}")
        if rule.get("type", "text") not in TYPES:
            raise ValueError(f"unknown type for {name!r}")
        for flag in ("required", "nonempty", "unique"):
            if flag in rule and type(rule[flag]) is not bool:
                raise ValueError(f"{name}.{flag} must be a boolean")
    return contract


def valid_value(value: str, kind: str) -> bool:
    try:
        if kind == "integer":
            int(value)
        elif kind == "number":
            return Decimal(value).is_finite()
        elif kind == "date":
            return dt.date.fromisoformat(value).isoformat() == value
        elif kind == "boolean":
            return value.lower() in {"true", "false"}
    except (ValueError, InvalidOperation):
        return False
    return True


def check(path: Path, contract: dict, delimiter: str = ",", limit: int = 100) -> dict:
    errors: list[dict] = []
    count = 0
    rows = 0
    seen: dict[str, set[str]] = {
        name: set() for name, rule in contract["columns"].items() if rule.get("unique", False)
    }

    def error(line: int, code: str, column: str | None, message: str) -> None:
        nonlocal count
        count += 1
        if len(errors) < limit:
            errors.append({"line": line, "code": code, "column": column, "message": message})

    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, delimiter=delimiter, strict=True)
        try:
            headers = next(reader, None)
            if not headers:
                error(1, "missing_header", None, "CSV has no header")
            else:
                header_line = reader.line_num
                frequencies = Counter(headers)
                for name, frequency in frequencies.items():
                    if not name.strip():
                        error(header_line, "blank_header", None, "Column name is blank")
                    if frequency > 1:
                        error(header_line, "duplicate_header", name, "Column name appears more than once")
                for name, rule in contract["columns"].items():
                    if name not in frequencies and rule.get("required", True):
                        error(header_line, "missing_column", name, "Required column missing")
                if not contract.get("allow_extra", True):
                    for name in headers:
                        if name not in contract["columns"]:
                            error(header_line, "extra_column", name, "Unexpected column")
                indexes = {name: i for i, name in enumerate(headers) if frequencies[name] == 1}
                for row in reader:
                    if not row:
                        continue
                    rows += 1
                    line = reader.line_num
                    if len(row) != len(headers):
                        error(line, "row_width", None, "Row width does not match header")
                        continue
                    for name, rule in contract["columns"].items():
                        if name not in indexes:
                            continue
                        value = row[indexes[name]].strip()
                        if not value:
                            if rule.get("nonempty", False):
                                error(line, "empty", name, "Value is required")
                            continue
                        if not valid_value(value, rule.get("type", "text")):
                            error(line, "invalid_type", name, f"Expected {rule.get('type', 'text')}")
                        if name in seen:
                            if value in seen[name]:
                                error(line, "duplicate_value", name, "Value must be unique")
                            seen[name].add(value)
        except csv.Error:
            error(reader.line_num or 1, "invalid_csv", None, "Malformed CSV quoting")
    return {"valid": count == 0, "rows_checked": rows, "error_count": count,
            "errors": errors, "errors_omitted": count - len(errors)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("contract", type=Path)
    parser.add_argument("--delimiter", default=",", help="one-character separator")
    parser.add_argument("--limit", type=int, default=100, help="maximum error details")
    parser.add_argument("--json", action="store_true", help="machine-readable report")
    args = parser.parse_args(argv)
    if len(args.delimiter) != 1 or args.delimiter in '\r\n"':
        parser.error("delimiter must be a single non-newline, nonquote character")
    if args.limit < 0:
        parser.error("limit must be nonnegative")
    try:
        report = check(args.csv, load_contract(args.contract), args.delimiter, args.limit)
    except (OSError, UnicodeError, ValueError, TypeError) as exc:
        print(f"csvcheck: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"{'PASS' if report['valid'] else 'FAIL'}: {report['rows_checked']} rows, {report['error_count']} errors")
        for item in report["errors"]:
            column = f" [{item['column']}]" if item["column"] is not None else ""
            print(f"  Line {item['line']}{column}: {item['message']}")
        if report["errors_omitted"]:
            print(f"  ... {report['errors_omitted']} more errors")
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
