# Changelog

## 0.2.1

- Unquoted JSON decimal bounds keep their exact precision instead of passing through a binary float (SaltGardenia, #4).
- Added a copyable GitHub Actions validation example (Sonike, #3).
- Documented installation from PyPI.

## 0.2.0

- Added package metadata and a command-line entry point for local installation.
- Added inclusive numeric minimum/maximum and explicit allowed-value constraints.
- Rejected duplicate JSON contract keys and invalid constraint definitions.
- Added six regression tests, CI configuration, and contribution templates.

## Initial source

- Implemented CSV header, width, required-value, unique-value and type checking.
- Added text/JSON reporting, examples and nine regression tests.
