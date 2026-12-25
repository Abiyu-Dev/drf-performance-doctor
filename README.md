# drf-performance-doctor

[![CI](https://github.com/Abiyu-Dev/drf-performance-doctor/actions/workflows/ci.yml/badge.svg)](https://github.com/Abiyu-Dev/drf-performance-doctor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)

A skill for coding agents, and a toolkit for people, that finds and fixes performance problems in
Django REST Framework APIs. It enforces one loop: **measure, diagnose, fix, verify.**

Slow DRF endpoints are almost always slow because of the database: a query per row (N+1), a table scan,
or a response with far too many rows. Guessing wastes time. This project gives an agent (or you) the
tools to see the problem, a checklist for the fix, and a way to prove the fix worked.

## What is inside

```
skill/drf-performance-doctor/
  SKILL.md              instructions an agent loads when a task matches
  scripts/
    query_profile.py    count and group the SQL queries behind one endpoint
    scan_static.py      scan source code for common DRF performance mistakes
    sql_utils.py        groups queries that differ only in their parameters
  references/           short documents loaded on demand (N+1, querysets, serializers,
                        pagination, indexes, caching, workflow)
  examples/             a measured before and after
demo_project/           a small DRF project with deliberate performance problems
tests/                  tests for the scripts
evals/                  tasks and a rubric to test whether the skill helps an agent
```

## Install the skill

Copy the folder `skill/drf-performance-doctor/` into the skills directory of the agent you use (see
that agent's documentation for where skills live). The folder is self-contained.

The scripts also work without any agent:

- `query_profile.py` needs Django and Django REST Framework (your project already has them).
- `scan_static.py` and `sql_utils.py` use only the Python standard library.

Python 3.11 or newer.

## Measure an endpoint

Run from the folder that contains `manage.py`:

```bash
python path/to/skill/drf-performance-doctor/scripts/query_profile.py \
    --settings config.settings --url /api/books/
```

```
Endpoint:        GET /api/books/
Status:          200
Queries:         102
Exact repeats:   37
Same shape, different parameters: 61
Probable N+1:    YES (a query shape repeating more than 5 times)

Most repeated query shapes:
    50x  SELECT "library_author"."id", "library_author"."name" FROM "library_author" WHERE ...
    50x  SELECT "library_publisher"."id", "library_publisher"."name" FROM "library_publisher" WHERE ...
```

Useful options:

| Option | Purpose |
|---|---|
| `--user NAME` | Authenticate as an existing user |
| `--method`, `--json-body` | Profile POST, PUT, PATCH or DELETE (always rolled back) |
| `--format json` | Machine-readable output |
| `--explain` | Show the database query plan for the slowest SELECT statements |
| `--max-queries N` | Exit with code 2 if the endpoint runs more queries than N |
| `--expect-status 200` | Exit with code 3 if the status differs (an error page also runs few queries) |
| `--n-plus-one-threshold N` | How many repeats count as N+1 (default 5) |

Profile against a local or staging database that holds realistic amounts of data, never production.
Changes made by the request are rolled back.

## Scan the source

```bash
python path/to/skill/drf-performance-doctor/scripts/scan_static.py path/to/apps
```

| Rule | Finds | Confidence |
|---|---|---|
| PERF001 | Nested serializer, dotted `source` or `Meta.depth`, used by a view whose queryset has no `select_related` or `prefetch_related` | medium |
| PERF002 | `SerializerMethodField` method that queries the database | medium |
| PERF003 | List view with no `pagination_class` | low |
| PERF004 | `len(queryset)` or `if queryset:` where `.count()` or `.exists()` would do | medium |
| PERF005 | Database call inside a loop or comprehension | medium |
| PERF006 | `StringRelatedField`, `SlugRelatedField`, `HyperlinkedRelatedField` or many-valued `PrimaryKeyRelatedField` over a plain queryset | medium |

Exit code is 1 when findings reach `--fail-on` (default: warnings). Use `--select`, `--ignore` and
`--format json` as needed.

### Known limitations

The scanner is a heuristic. It reads source code and never runs it, so it cannot see:

- settings (for example a global `DEFAULT_PAGINATION_CLASS`, which makes PERF003 a false positive),
- `get_serializer_class()` overrides and serializers chosen at runtime,
- classes defined in installed packages,
- whether a relation is prefetched somewhere other than the view's queryset,
- missing database indexes.

Class names are matched across files by name, so two classes with the same name in different apps can
be confused. `len(qs)` and `if qs:` are reported even when the queryset is iterated afterwards, where
they are harmless. Treat every finding as a candidate and confirm it with the profiler.

The profiler measures the default database connection only, and its `--explain` option supports
SQLite, PostgreSQL and MySQL.

## Try it on the demo project

```bash
pip install -r requirements-dev.txt
cd demo_project
python manage.py migrate
python manage.py seed_demo
python ../skill/drf-performance-doctor/scripts/query_profile.py --settings config.settings --url /api/books/
python ../skill/drf-performance-doctor/scripts/query_profile.py --settings config.settings --url /api/books-fast/
python ../skill/drf-performance-doctor/scripts/scan_static.py library --exclude tests
```

`demo_project/README.md` lists every deliberate problem and its fixed twin. `skill/drf-performance-doctor/examples/before_after_nplus1.md` shows measured results.

## Development

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows (macOS and Linux: source .venv/bin/activate)
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
mypy
pytest
```

Tested with Python 3.12, Django 6.1 and Django REST Framework 3.18. CI also runs Python 3.11.
See `CONTRIBUTING.md` before opening a pull request.

## Does the skill help an agent?

The `evals/` folder contains eight tasks, a scoring rubric and a results template for answering that
question honestly. **No results have been recorded yet.** Until they are, this repository makes no
claim about how much the skill improves an agent's work. The scripts and documents themselves are
tested and the numbers in the examples were measured.

## License

MIT. See `LICENSE`.
