#!/usr/bin/env python3
"""Measure the SQL queries a Django REST Framework endpoint runs.

Example (from the project root, where manage.py lives):

    python query_profile.py --settings config.settings --url /api/books/

The request is made in-process with DRF's APIClient and always rolled back, so
profiling never changes data. Exit codes: 0 success, 1 setup or usage error,
2 when --max-queries is given and exceeded, 3 when --expect-status is given and the
response has a different status code.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from typing import Any

from sql_utils import normalize_sql

ALLOWED_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
_TRANSACTION_CONTROL = re.compile(r"^\s*(BEGIN|COMMIT|ROLLBACK|SAVEPOINT|RELEASE)\b", re.IGNORECASE)


class ProfileError(Exception):
    """A problem the user can fix (bad settings, unknown user, bad JSON body)."""


@dataclass
class Report:
    method: str
    url: str
    status_code: int
    query_count: int
    sql_time_ms: float
    wall_time_ms: float
    response_bytes: int
    duplicate_queries: int
    similar_queries: int
    n_plus_one_suspected: bool
    n_plus_one_threshold: int
    top_repeated: list[dict[str, Any]] = field(default_factory=list)
    query_plans: list[dict[str, Any]] = field(default_factory=list)


def is_transaction_control(sql: str) -> bool:
    """True for BEGIN/COMMIT/SAVEPOINT statements, which are not real queries."""
    return bool(_TRANSACTION_CONTROL.match(sql))


def analyze_queries(queries: list[dict[str, str]], threshold: int = 5) -> dict[str, Any]:
    """Group captured queries and compute the numbers shown in the report.

    ``queries`` uses Django's format: dicts with "sql" and "time" (seconds, as text).
    A query shape that runs more than ``threshold`` times is flagged as a probable N+1.
    """
    statements = [
        (q["sql"], float(q.get("time") or 0))
        for q in queries
        if not is_transaction_control(q["sql"])
    ]
    sql_time_ms = sum(t for _, t in statements) * 1000

    # normalized shape -> exact SQL text -> number of executions
    groups: dict[str, Counter[str]] = defaultdict(Counter)
    for sql, _ in statements:
        groups[normalize_sql(sql)][sql] += 1

    duplicates = 0  # exact same SQL and parameters run more than once
    similar = 0  # same shape, different parameters
    repeated: list[dict[str, Any]] = []
    for shape, variants in groups.items():
        total = sum(variants.values())
        distinct = len(variants)
        duplicates += total - distinct
        similar += distinct - 1
        if total > 1:
            repeated.append({"count": total, "distinct_parameter_sets": distinct, "sql": shape})
    repeated.sort(key=lambda item: (-item["count"], item["sql"]))

    return {
        "query_count": len(statements),
        "sql_time_ms": round(sql_time_ms, 2),
        "duplicate_queries": duplicates,
        "similar_queries": similar,
        "n_plus_one_suspected": any(item["count"] > threshold for item in repeated),
        "top_repeated": repeated[:5],
    }


def setup_django(settings_module: str, project_dir: str) -> None:
    """Point Python at the project and initialise Django."""
    project_path = os.path.abspath(project_dir)
    if project_path not in sys.path:
        sys.path.insert(0, project_path)
    os.environ["DJANGO_SETTINGS_MODULE"] = settings_module
    try:
        import django

        django.setup()
    except Exception as exc:  # settings import errors can be of any type
        raise ProfileError(f"Could not load Django settings '{settings_module}': {exc}") from exc

    from django.test.utils import setup_test_environment

    try:
        setup_test_environment()  # adds "testserver" to ALLOWED_HOSTS
    except RuntimeError:
        pass  # already set up, for example when running under pytest


def explain_plans(queries: list[dict[str, str]], limit: int = 3) -> list[dict[str, Any]]:
    """Run EXPLAIN on the slowest distinct SELECT statements."""
    from django.db import connection

    prefixes = {"sqlite": "EXPLAIN QUERY PLAN ", "postgresql": "EXPLAIN ", "mysql": "EXPLAIN "}
    prefix = prefixes.get(connection.vendor)
    if prefix is None:
        return [{"sql": "", "plan": [f"EXPLAIN is not supported for '{connection.vendor}' here"]}]

    slowest: dict[str, tuple[float, str]] = {}
    for q in queries:
        sql = q["sql"]
        if not sql.lstrip().upper().startswith(("SELECT", "WITH")):
            continue
        shape = normalize_sql(sql)
        elapsed = float(q.get("time") or 0)
        if shape not in slowest or elapsed > slowest[shape][0]:
            slowest[shape] = (elapsed, sql)

    plans: list[dict[str, Any]] = []
    for shape, (_, sql) in sorted(slowest.items(), key=lambda kv: -kv[1][0])[:limit]:
        try:
            with connection.cursor() as cursor:
                cursor.execute(prefix + sql)
                rows = cursor.fetchall()
            if connection.vendor == "sqlite":
                lines = [str(row[-1]) for row in rows]
            else:
                lines = [" | ".join(str(col) for col in row) for row in rows]
        except Exception as exc:
            lines = [f"EXPLAIN failed: {exc}"]
        plans.append({"sql": shape, "plan": lines})
    return plans


def profile_request(
    url: str,
    method: str = "GET",
    username: str | None = None,
    json_body: Any = None,
    threshold: int = 5,
    explain: bool = False,
) -> Report:
    """Call ``url`` in-process, capture its queries and return a Report.

    Django must already be set up. All database changes made by the request are
    rolled back.
    """
    from django.contrib.auth import get_user_model
    from django.db import connection, transaction
    from django.test.utils import CaptureQueriesContext
    from rest_framework.test import APIClient

    method = method.lower()
    if method not in ALLOWED_METHODS:
        raise ProfileError(f"Unsupported method '{method}'. Use one of: {sorted(ALLOWED_METHODS)}")

    client = APIClient()
    client.raise_request_exception = False  # report 500s instead of crashing

    if username:
        user_model = get_user_model()
        try:
            user = user_model.objects.get(**{user_model.USERNAME_FIELD: username})
        except user_model.DoesNotExist as exc:
            raise ProfileError(f"No user named '{username}' in the database.") from exc
        client.force_authenticate(user=user)

    kwargs: dict[str, Any] = {}
    if json_body is not None and method in {"post", "put", "patch", "delete"}:
        kwargs = {"data": json_body, "format": "json"}

    start = time.perf_counter()
    with transaction.atomic():
        with CaptureQueriesContext(connection) as context:
            response = getattr(client, method)(url, **kwargs)
            if getattr(response, "streaming", False):
                size = len(b"".join(response.streaming_content))
            else:
                size = len(response.content)
        transaction.set_rollback(True)  # profiling must never change data
    wall_ms = (time.perf_counter() - start) * 1000

    queries = list(context.captured_queries)
    stats = analyze_queries(queries, threshold)
    plans = explain_plans(queries) if explain else []

    return Report(
        method=method.upper(),
        url=url,
        status_code=response.status_code,
        wall_time_ms=round(wall_ms, 2),
        response_bytes=size,
        n_plus_one_threshold=threshold,
        query_plans=plans,
        **stats,
    )


def format_text(report: Report) -> str:
    """Human-readable report."""
    verdict = "YES" if report.n_plus_one_suspected else "no"
    lines = [
        f"Endpoint:        {report.method} {report.url}",
        f"Status:          {report.status_code}",
        f"Queries:         {report.query_count}",
        f"SQL time:        {report.sql_time_ms} ms",
        f"Wall time:       {report.wall_time_ms} ms",
        f"Response size:   {report.response_bytes} bytes",
        f"Exact repeats:   {report.duplicate_queries}",
        f"Same shape, different parameters: {report.similar_queries}",
        f"Probable N+1:    {verdict} (a query shape repeating more than "
        f"{report.n_plus_one_threshold} times)",
    ]
    if report.top_repeated:
        lines += ["", "Most repeated query shapes:"]
        for item in report.top_repeated:
            sql = item["sql"]
            shown = sql if len(sql) <= 160 else sql[:157] + "..."
            lines.append(f"  {item['count']:>4}x  {shown}")
    if report.n_plus_one_suspected:
        lines += [
            "",
            "Next: find what touches a related object once per row (a nested serializer, a",
            "SerializerMethodField, a *RelatedField) and read references/n-plus-one.md.",
        ]
    if report.query_plans:
        lines += ["", "Query plans (slowest distinct SELECT statements):"]
        for item in report.query_plans:
            shown = item["sql"] if len(item["sql"]) <= 160 else item["sql"][:157] + "..."
            lines.append(f"  {shown}")
            lines += [f"      {row}" for row in item["plan"]]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Count and analyze the SQL queries behind one Django REST Framework endpoint."
    )
    parser.add_argument("--settings", required=True, help="Settings module, e.g. config.settings")
    parser.add_argument("--url", required=True, help="Path to request, e.g. /api/books/?page=1")
    parser.add_argument("--method", default="GET", help="HTTP method (default GET)")
    parser.add_argument("--user", help="Username to authenticate as (force_authenticate)")
    parser.add_argument("--json-body", help="JSON request body for POST/PUT/PATCH/DELETE")
    parser.add_argument("--project-dir", default=".", help="Folder containing manage.py")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument(
        "--n-plus-one-threshold",
        type=int,
        default=5,
        help="Flag a query shape that repeats more than this many times (default 5)",
    )
    parser.add_argument(
        "--max-queries",
        type=int,
        help="Exit with code 2 if the endpoint runs more queries than this",
    )
    parser.add_argument(
        "--expect-status",
        type=int,
        help="Exit with code 3 if the response status differs (guards against profiling a 404)",
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Print the database query plan for the slowest distinct SELECT statements",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        body = json.loads(args.json_body) if args.json_body else None
    except json.JSONDecodeError as exc:
        print(f"error: --json-body is not valid JSON: {exc}", file=sys.stderr)
        return 1

    try:
        setup_django(args.settings, args.project_dir)
        report = profile_request(
            args.url,
            method=args.method,
            username=args.user,
            json_body=body,
            threshold=args.n_plus_one_threshold,
            explain=args.explain,
        )
    except ProfileError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        print(json.dumps(asdict(report), indent=2))
    else:
        print(format_text(report))

    if args.expect_status is not None and report.status_code != args.expect_status:
        print(
            f"\nFAILED: status {report.status_code}, expected {args.expect_status}.",
            file=sys.stderr,
        )
        return 3
    if args.expect_status is None and report.status_code >= 400:
        print(
            f"\nwarning: the response was HTTP {report.status_code}. You are measuring an "
            "error response, so these numbers do not describe the real endpoint.",
            file=sys.stderr,
        )
    if args.max_queries is not None and report.query_count > args.max_queries:
        print(
            f"\nFAILED: {report.query_count} queries, budget is {args.max_queries}.",
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
