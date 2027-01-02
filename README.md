# DataFlow CSV Check

A small, dependency-free Python command-line tool that validates a CSV against a reusable JSON contract before the data enters a report, spreadsheet, or script. Everything runs locally; no accounts or network access needed.

## Quick start

The published v0.2.1 release does not yet support `--encoding` or `min_rows`.
Those features are available when [installing from source](#install-from-source)
on the main branch. For the PyPI release, see the [v0.2.1 README](https://github.com/sssalty3412/dataflow-csv-check/blob/v0.2.1/README.md).

Install from [PyPI](https://pypi.org/project/dataflow-csv-check/):

```sh
python -m pip install dataflow-csv-check
dataflow-csv-check --version
```

Requires Python 3.10 or newer. Clone the repository or download its source, then run:

```sh
python csvcheck.py orders.csv contract.json
python csvcheck.py orders.csv contract.json --json
python -m unittest -v
```

The included example is synthetic. It should report two rows and zero errors.

## JSON report format

Use `--json` for a machine-readable report. The command exits with the same
codes as text mode: `0` when valid, `1` when validation fails, and `2` for
usage, input, or contract errors.

Passing example (uses the synthetic files in this repository):

```sh
python csvcheck.py orders.csv contract.json --json
```

```json
{
  "valid": true,
  "rows_checked": 2,
  "error_count": 0,
  "errors": [],
  "errors_omitted": 0
}
```

Failing example with synthetic data:

`bad-orders.csv`

```csv
order_id,amount
1001,5.00
1001,not-a-number
,7.50
1002,1.00
1003,2.00
```

`bad-contract.json`

```json
{
  "columns": {
    "order_id": {"type": "integer", "required": true, "nonempty": true, "unique": true},
    "amount": {"type": "number", "required": true, "nonempty": true, "min": 0}
  }
}
```

```sh
python csvcheck.py bad-orders.csv bad-contract.json --json --limit 2
```

```json
{
  "valid": false,
  "rows_checked": 5,
  "error_count": 3,
  "errors": [
    {
      "line": 3,
      "code": "duplicate_value",
      "column": "order_id",
      "message": "Value must be unique"
    },
    {
      "line": 3,
      "code": "invalid_type",
      "column": "amount",
      "message": "Expected number"
    }
  ],
  "errors_omitted": 1
}
```

Top-level fields:

- `valid`: `true` only when no validation errors were found.
- `rows_checked`: number of data rows checked (the header and blank lines are not counted).
- `error_count`: total number of validation errors found.
- `errors`: the error entries included in this report.
- `errors_omitted`: how many additional errors were found but not included (`error_count - len(errors)`).

Each error entry contains:

- `line`: the physical CSV line number where the problem was detected.
- `code`: a stable machine-readable error code (for example `missing_column`, `invalid_type`, `duplicate_value`).
- `column`: the column name, or `null` when the error is not tied to one column.
- `message`: a short human-readable description. Reports do not include field values.

`--limit` controls how many error entries are included in `errors`; it does not change `rows_checked`, `error_count`, or whether the command fails. With `--limit 0`, `errors` is empty but counts still reflect the full result.

## Spreadsheet exports

CSV files default to UTF-8 with or without a byte order mark. On main (not yet
in v0.2.1), pass a Python text encoding name to read CSV files in a different
encoding. The JSON contract must always be UTF-8.

```sh
dataflow-csv-check orders.csv contract.json --encoding windows-1252
```

The Python equivalent is `check(path, contract, encoding="windows-1252")`.
For UTF-16 exports with a byte order mark, use `--encoding utf-16`.
An unknown encoding or a decoding error exits with code 2.

## Install from source

Build and install the local source using Python's packaging tools:

```sh
python -m pip install .
dataflow-csv-check --version
dataflow-csv-check orders.csv contract.json
```

The CLI has no runtime dependencies. Use `python -m pip install dataflow-csv-check` for the latest published release.

## Check CSV files on pull requests

Copy the synthetic [orders.csv](orders.csv) and [contract.json](contract.json) to
your repository root. Save this workflow as `.github/workflows/check-csv.yml`.
Keep both the data and the contract synthetic. Never commit private customer data.

```yaml
name: Check CSV
on: [pull_request]
permissions:
  contents: read

jobs:
  validate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          path: project
          persist-credentials: false
      - uses: actions/checkout@v7
        with:
          repository: sssalty3412/dataflow-csv-check
          ref: 31d561ede91b7476468288d3231bcf46914eeb3d # v0.2.0
          path: checker
          persist-credentials: false
      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"
      - run: python -I checker/csvcheck.py project/orders.csv project/contract.json
```

The second checkout supplies the validator directly from source. To check other
files, change the two paths starting with `project/` in the last step.

The sample prints `PASS: 2 rows, 0 errors` (exit 0). Try changing the second
`order_id` from `1002` to `1001`. The duplicate fails validation (exit 1).
A missing file or invalid contract returns exit 2. Both nonzero exits fail the
job. To block merging on failure, make `validate` a required status check.

## Contract format

```json
{
  "allow_extra": false,
  "columns": {
    "customer_id": {"type": "integer", "required": true, "nonempty": true, "unique": true},
    "status": {"choices": ["active", "inactive"]},
    "balance": {"type": "number", "min": 0, "max": "10000.00"},
    "signup_date": {"type": "date"}
  }
}
```

On main (not yet in v0.2.1), set `"min_rows": 1` alongside `"columns"` to catch
header-only exports. This optional nonnegative integer defaults to 0. The header
and blank lines do not count.
Fewer records produce a `too_few_rows` error and exit status 1 even with `--limit 0`.

Each column defaults to required, type text, and allows empty or repeated values unless stated otherwise. Supported types: text, integer, finite number, ISO date (YYYY-MM-DD), and boolean (true/false, case insensitive). Whitespace around values is trimmed. Unique checks compare trimmed strings, not normalized numbers. A missing optional column is permitted. Unknown and duplicate JSON contract properties are rejected.

Optional `choices` restricts nonempty values to an explicit, case-sensitive list of trimmed strings. Numeric `min` and `max` bounds are inclusive and compare using exact decimal arithmetic; they can be JSON numbers or decimal strings. Starting with v0.2.1, both forms keep the value as written: an unquoted bound such as ``0.1234567890123456789`` is compared exactly, not rounded through a binary float. Empty optional values skip these checks.

`--delimiter ';'` selects a single-character separator. `--limit 20` limits diagnostic detail without changing the total error count. Reports list physical line endings for multiline records, and never print field values; column names are visible.

| Exit | Meaning |
| --- | --- |
| 0 | Requested contract checks passed |
| 1 | CSV data or header failed validation |
| 2 | Invalid command, unreadable input, or malformed contract |

## Limitations

This is an early version, not a substitute for all business-specific validation. It does not check email formats, cross-column rules, or arbitrary date formats. It streams rows but stores distinct values for unique columns, so those columns can use substantial memory on large datasets. Releases are available on PyPI and GitHub.

## Contributing

Open an issue with a small synthetic example and expected behavior before proposing broader changes. Bug fixes and documentation improvements are welcome. Include regression tests, do not upload real customer data, and follow repository contribution guidance.

New contributors can browse [good first issues](https://github.com/sssalty3412/dataflow-csv-check/labels/good%20first%20issue).

## License

MIT.
