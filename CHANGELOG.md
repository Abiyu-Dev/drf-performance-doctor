# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0] - 2026-12-25

### Added

- `query_profile.py`: runs one endpoint in-process and reports query count, repeated and similar
  queries, probable N+1 patterns, response size and timing. Options: `--user`, `--method`,
  `--json-body`, `--format json`, `--explain`, `--max-queries`, `--expect-status` and
  `--n-plus-one-threshold`. Every request is rolled back.
- `sql_utils.py`: `normalize_sql` groups statements that differ only in their parameters.
- `scan_static.py`: heuristic scanner with rules PERF001 to PERF006, text and JSON output,
  `--select`, `--ignore` and `--fail-on`.
- Skill definition (`SKILL.md`) and reference documents: workflow, N+1 queries, queryset
  optimization, serializers, pagination and filtering, indexes, caching.
- A measured before and after example.
- Demo project with five deliberate problems and their fixed twins, plus a repeatable `seed_demo`
  command.
- Evaluation tasks, a scoring rubric and a results template.
- Tests, linting, type checking and a CI workflow.
- Community files: license, contributing guide, code of conduct, issue and pull request templates.

[Unreleased]: https://github.com/Abiyu-Dev/drf-performance-doctor/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Abiyu-Dev/drf-performance-doctor/releases/tag/v0.1.0
