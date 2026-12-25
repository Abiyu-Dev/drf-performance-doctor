# Workflow: measure, diagnose, fix, verify

Contents: preconditions, the four steps, a report template, stopping rules.

## Preconditions

- Run commands from the folder containing `manage.py`.
- The database holds realistic data (hundreds or thousands of rows in the tables the endpoint
  reads). With two rows every endpoint looks fast.
- You know the settings module (`config.settings`, `myproject.settings.dev`, ...).
- Auth: if the endpoint needs a logged-in user, pick an existing username and pass `--user`.

## 1. Measure

```bash
python <skill>/scripts/query_profile.py --settings config.settings --url "/api/books/?page=1"
```

Write down: status code, number of queries, response size, probable N+1 (yes or no), and
the most repeated query shapes. Use `--format json` if you want to keep the raw numbers.

A non-200 status means you are measuring an error page. Fix the request first (wrong URL,
missing `--user`, `ALLOWED_HOSTS`).

Measure the realistic request: include the filters and `page` the clients really send.

## 2. Diagnose

Read the "Most repeated query shapes" list. The table names in each statement point at the
related model being loaded per row. Then look at the serializer for that relation:

- nested serializer or `source="relation.field"` -> `serializers.md`
- `SerializerMethodField` that touches a relation -> `serializers.md`
- `StringRelatedField` and friends -> `n-plus-one.md`
- a model `__str__` or property that reads a relation -> `n-plus-one.md`

Optional: `python <skill>/scripts/scan_static.py <app folder>` lists candidates. A finding
that the profiler does not confirm is not a problem you have measured.

If query count is low but the endpoint is still slow, check response size (pagination), then
run with `--explain` (indexes), then look at Python-side work in the serializer.

## 3. Fix

- One change at a time, so you know which change caused which improvement.
- Prefer changing the view's queryset. It keeps serializers reusable.
- Keep the response body identical unless the user asked for a change.
- If the fix is a breaking API change (for example adding pagination to an endpoint that
  returned a bare list), say so explicitly and update the tests that expect the old shape.

## 4. Verify

1. Run the profiler on the exact same URL and compare.
2. Run the project's test suite.
3. Compare the response body before and after if you can (the tests usually do this; if not,
   save the JSON before changing anything).

## Report template

| Endpoint | Queries before | Queries after | Response bytes before | Response bytes after | Change |
|---|---|---|---|---|---|
| GET /api/... | | | | | one line describing the fix |

Add: tests run and their result, anything you did not measure, and any trade-off (more memory,
wider join, a new index that slows writes, a breaking response change).

## Stopping rules

- Stop when the endpoint meets the user's goal or the remaining queries are all necessary.
  A list endpoint with a count query, a data query and one prefetch (3 queries) is normal.
- If you cannot reproduce the slowness locally, say so instead of changing code.
- If the profiler and the user's report disagree (the user says slow, you measure fast), ask
  about the exact request (filters, user, page, data volume) before continuing.
