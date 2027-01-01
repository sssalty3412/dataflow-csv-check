# DataFlow CSV Check

A small, dependency-free Python command-line tool that validates a CSV against a reusable JSON contract before the data enters a report, spreadsheet, or script. Everything runs locally; no accounts or network access needed.

## Quick start

Requires Python 3.10 or newer. Clone the repository or download its source, then run:

```sh
python csvcheck.py orders.csv contract.json
python csvcheck.py orders.csv contract.json --json
python -m unittest -v
```

The included example is synthetic. It should report two rows and zero errors.

## Contract format

```json
{
  "allow_extra": false,
  "columns": {
    "customer_id": {"type": "integer", "required": true, "nonempty": true, "unique": true},
    "email": {"type": "text", "nonempty": true},
    "signup_date": {"type": "date"}
  }
}
```

Each column defaults to required, type text, and allows empty or repeated values unless stated otherwise. Supported types: text, integer, finite number, ISO date (YYYY-MM-DD), and boolean (true/false, case insensitive). Whitespace around values is trimmed. Unique checks compare trimmed strings, not normalized numbers. A missing optional column is permitted. Unknown contract properties are rejected.

`--delimiter ';'` selects a single-character separator. `--limit 20` limits diagnostic detail without changing the total error count. Reports list physical line endings for multiline records, and never print field values; column names are visible.

| Exit | Meaning |
| --- | --- |
| 0 | Requested contract checks passed |
| 1 | CSV data or header failed validation |
| 2 | Invalid command, unreadable input, or malformed contract |

## Limitations

This is an early version, not a substitute for all business-specific validation. It does not check email formats, cross-column rules, or arbitrary date formats. It streams rows but stores distinct values for unique columns, so those columns can use substantial memory on large datasets. It is a CLI, not yet a published package.

## Contributing

Open an issue with a small synthetic example and expected behavior before proposing broader changes. Bug fixes and documentation improvements are welcome. Include regression tests, do not upload real customer data, and follow repository contribution guidance.

## License

MIT.
