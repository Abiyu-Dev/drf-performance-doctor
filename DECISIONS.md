# Design decisions

Short records of choices made and the alternatives that were rejected.

## A skill with scripts, not only documents

**Decision:** ship runnable scripts next to the instructions.
**Alternatives:** a single "DRF best practices" document.
**Why:** agents already know general DRF advice. What they lack is evidence about the project in front
of them. A profiler turns "this might be slow" into a number, and a fixed workflow makes "verify" a
command instead of a promise.

## The profiler runs in-process

**Decision:** call the endpoint with DRF's `APIClient` and capture queries with Django's
`CaptureQueriesContext`.
**Alternatives:** run a server and use middleware or a debug toolbar; parse database logs.
**Why:** no server to start, works with any project that has settings, and gives exact SQL and timings
for one request. Cost: it measures one request without network or middleware that a real deployment adds.

## Always roll back

**Decision:** wrap every profiled request in a transaction that is rolled back.
**Why:** profiling a POST or a GET with side effects must never change data. Cost: behavior that depends
on a commit (signals on commit, background jobs) is not exercised.

## Group queries by their shape

**Decision:** replace literals with `?` (`normalize_sql`) and count repeats per shape. A shape repeating
more than a threshold (default 5) is a probable N+1.
**Alternatives:** compare raw SQL text; compare table names.
**Why:** an N+1 is the same query with different ids. Raw text never matches, table names are too coarse.
Cost: a fixed threshold is a heuristic, so it is configurable and the report shows the evidence.

## The scanner is standard library only

**Decision:** use `ast`, never import or run the code under scan.
**Alternatives:** import Django and inspect real serializers and views.
**Why:** it works on any checkout without a configured environment and is safe on untrusted code. Cost:
it cannot see settings or runtime behavior, so every rule is labelled as a heuristic with a confidence level.

## Rules report candidates, not verdicts

**Decision:** each finding has a confidence level and a suggestion, and the workflow requires confirming
with the profiler before changing code.
**Why:** static analysis of dynamic code produces false positives. Treating findings as proof would lead to
unmeasured "optimizations".

## Guard against measuring an error page

**Decision:** warn on HTTP 400 and above, and offer `--expect-status`.
**Why:** a 404 runs very few queries, so a query budget check passes on a URL that does not exist. Found
while writing the evaluation tasks.

## Demo project with twins

**Decision:** every slow endpoint has a fast twin returning identical data, and tests assert the equality.
**Why:** it makes the claim "the fix does not change the output" testable, and gives measurable examples
that do not depend on any private project.

## Evaluations ship without results

**Decision:** include tasks and a rubric, leave the results empty until real runs exist.
**Why:** a claim that the skill improves agent work needs evidence. Publishing the method first keeps the
project honest and lets others reproduce the runs.
