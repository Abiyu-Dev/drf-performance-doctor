---
name: drf-performance-doctor
description: Diagnose and fix slow Django REST Framework (DRF) endpoints by measuring SQL queries before changing code. Use this skill whenever the user mentions a slow API or slow DRF view, N+1 queries, too many queries, select_related or prefetch_related, slow serializers, SerializerMethodField cost, nested serializers, missing pagination, huge list responses, slow filtering or search, missing database indexes, or asks to review or optimize a DRF viewset or serializer for performance, even if they never say "performance" or "N+1". Includes a query profiler that counts and groups the queries behind an endpoint, a static scanner for common DRF performance mistakes, and a measure, diagnose, fix, verify workflow.
---

# DRF Performance Doctor

Slow DRF endpoints are almost always slow because of the database: too many queries,
queries that scan whole tables, or responses that carry far more rows than needed.
Guessing wastes time and often makes things worse. This skill makes you **measure first,
change one thing, and measure again.**

## The rule

Never say an endpoint got faster unless you measured it before and after with
`scripts/query_profile.py` and can show both numbers. Never change the shape of an API
response while optimizing unless the user asked for that.

## Setup

Run commands from the folder that contains `manage.py`. `<skill>` below means the folder
this file lives in.

1. The project needs a database with **realistic amounts of data**. An N+1 problem is
   invisible with two rows. If the dev database is nearly empty, create test data first
   (a management command, a fixture, or a factory) and tell the user you did.
2. Never profile against a production database. Use a local or staging copy.
3. Find the settings module name (for example `config.settings`).

## Workflow

Follow these four steps in order. The full version with a report template is in
`references/workflow.md`.

**1. Measure.** Profile the slow endpoint:

```bash
python <skill>/scripts/query_profile.py --settings config.settings --url /api/books/
```

Record the query count, response size, and whether it reports a probable N+1.
Add `--user <username>` if the endpoint needs authentication, and `--explain` to see the
database's query plan for the slowest SELECT statements.

**2. Diagnose.** Match what you saw to a cause:

| What you see | Likely cause | Read |
|---|---|---|
| One query shape repeats once per row | N+1: a related object is loaded per item | `references/n-plus-one.md` |
| Repeats come from a nested serializer, `source="a.b"`, or a `*RelatedField` | Missing `select_related` or `prefetch_related` | `references/serializers.md`, `references/queryset-optimization.md` |
| One extra `COUNT` or `SELECT` per row from a `SerializerMethodField` | Query inside a method field | `references/serializers.md` |
| Few queries but a very large response, or a list endpoint with no `page` in the URL | No pagination | `references/pagination-and-filtering.md` |
| Few queries, but `--explain` shows a full table scan (`SCAN` in SQLite, `Seq Scan` in PostgreSQL) on a filtered column | Missing index | `references/indexes.md` |
| Repeated identical work across requests, queries already minimal | Caching may help | `references/caching.md` |

You can also scan the source for known patterns. This is a heuristic: it finds candidates,
it does not prove anything.

```bash
python <skill>/scripts/scan_static.py path/to/your/apps
```

Findings include a confidence level. Confirm every finding with the profiler before
changing code.

**3. Fix.** Change one thing at a time, using the smallest change that removes the
measured cause. Prefer the queryset (`select_related`, `prefetch_related`, `annotate`)
over rewriting serializers. Read the matching reference file first: each one lists the
trade-offs of its fix.

**4. Verify.** Run the profiler again on the same URL and compare. Then run the project's
tests. If the response body changed unintentionally, the fix is wrong.

## Reading the profiler output

- `Queries` is the number of SQL statements for one request (transaction control
  statements are not counted).
- `Same shape, different parameters` counts repeated statements that differ only in
  their values. This is the N+1 signature.
- `Exact repeats` counts identical statements with identical values. Often harmless
  (the same author appearing on several rows) but worth knowing about.
- `Probable N+1` turns on when one query shape runs more than the threshold times
  (default 5, change with `--n-plus-one-threshold`).
- `--max-queries N` makes the command exit with code 2 when the budget is exceeded, which
  turns a fix into a pass or fail check. Pair it with `--expect-status 200` (exit code 3 on a
  different status), because an error page such as a 404 also runs very few queries. The
  profiler prints a warning whenever the response status is 400 or higher.
- `--format json` prints the same data in a machine-readable form.
- All changes made by the request are rolled back, so profiling a POST does not leave data
  behind.

## Scanner rules

| Rule | Finds | Confidence |
|---|---|---|
| PERF001 | Serializer with a nested serializer, a dotted `source`, or `Meta.depth`, used by a view whose queryset has no `select_related` or `prefetch_related` | medium |
| PERF002 | `SerializerMethodField` method that queries the database | medium |
| PERF003 | List view with no `pagination_class` (settings may already paginate) | low |
| PERF004 | `len(queryset)` or `if queryset:` where `.count()` or `.exists()` would do | medium |
| PERF005 | Database call inside a loop or comprehension | medium |
| PERF006 | `StringRelatedField`, `SlugRelatedField`, `HyperlinkedRelatedField` or a many-valued `PrimaryKeyRelatedField` over a plain queryset | medium |

Known blind spots: the scanner cannot see settings, `get_serializer_class` overrides,
mixins from other packages, or anything decided at runtime. It also cannot detect missing
indexes. Use `--ignore PERF003` when settings already set a default paginator.

## Things not to do

- Do not add caching to hide a query problem. Fix the queries first (`references/caching.md`).
- Do not add an index without checking that a query actually filters or sorts on that column
  (`references/indexes.md`), and do not generate index migrations for large production
  tables without reading the migration-safety section.
- Do not switch to `values()` or raw SQL to save a few queries if it changes the output or
  skips serializer validation and permissions.
- Do not "optimize" endpoints that were not measured. Report them as unmeasured.

## Reporting

End with a short before and after table for each endpoint you touched: queries, response
size, and the change that caused the difference. State anything you did not verify.
