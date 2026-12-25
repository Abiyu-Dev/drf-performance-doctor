import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from query_profile import ProfileError, analyze_queries, is_transaction_control, profile_request

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "skill" / "drf-performance-doctor" / "scripts" / "query_profile.py"
DEMO = ROOT / "demo_project"


def q(sql: str, time: str = "0.001") -> dict[str, str]:
    return {"sql": sql, "time": time}


# ------------------------------------------------------------- pure analysis


def test_transaction_control_statements_are_ignored() -> None:
    assert is_transaction_control("SAVEPOINT s1")
    assert is_transaction_control("  release savepoint s1")
    assert is_transaction_control("BEGIN")
    assert not is_transaction_control("SELECT 1")
    result = analyze_queries([q("SAVEPOINT a"), q("SELECT 1"), q("RELEASE SAVEPOINT a")])
    assert result["query_count"] == 1


def test_repeated_shape_with_different_parameters_is_similar() -> None:
    queries = [q(f'SELECT * FROM "a" WHERE "id" = {n}') for n in range(10)]
    result = analyze_queries(queries, threshold=5)
    assert result["query_count"] == 10
    assert result["similar_queries"] == 9
    assert result["duplicate_queries"] == 0
    assert result["n_plus_one_suspected"] is True
    assert result["top_repeated"][0]["count"] == 10
    assert result["top_repeated"][0]["distinct_parameter_sets"] == 10


def test_exact_repeats_are_duplicates() -> None:
    queries = [q('SELECT * FROM "a" WHERE "id" = 1')] * 3
    result = analyze_queries(queries, threshold=5)
    assert result["duplicate_queries"] == 2
    assert result["similar_queries"] == 0
    assert result["n_plus_one_suspected"] is False


def test_threshold_is_exclusive() -> None:
    queries = [q(f"SELECT * FROM a WHERE id = {n}") for n in range(5)]
    assert analyze_queries(queries, threshold=5)["n_plus_one_suspected"] is False
    assert analyze_queries(queries, threshold=4)["n_plus_one_suspected"] is True


def test_sql_time_is_summed_in_milliseconds() -> None:
    result = analyze_queries([q("SELECT 1", "0.002"), q("SELECT 2", "0.003")])
    assert result["sql_time_ms"] == pytest.approx(5.0)


def test_no_queries() -> None:
    result = analyze_queries([])
    assert result["query_count"] == 0
    assert result["top_repeated"] == []
    assert result["n_plus_one_suspected"] is False


# ------------------------------------------- in-process, against the demo project


@pytest.mark.parametrize(
    ("slow", "fast", "slow_min", "fast_max"),
    [
        ("/api/books/", "/api/books-fast/", 100, 2),
        ("/api/authors/", "/api/authors-fast/", 20, 3),
        ("/api/books-counts/", "/api/books-counts-fast/", 50, 2),
    ],
)
def test_fixed_endpoints_run_far_fewer_queries(
    seeded: None, slow: str, fast: str, slow_min: int, fast_max: int
) -> None:
    broken = profile_request(slow)
    fixed = profile_request(fast)
    assert broken.status_code == fixed.status_code == 200
    assert broken.query_count >= slow_min
    assert broken.n_plus_one_suspected is True
    assert fixed.query_count <= fast_max
    assert fixed.n_plus_one_suspected is False


def test_pagination_shrinks_the_response(seeded: None) -> None:
    unpaged = profile_request("/api/reviews/")
    paged = profile_request("/api/reviews-paged/")
    assert unpaged.query_count == 1
    assert paged.response_bytes * 3 < unpaged.response_bytes


def test_explain_shows_scan_without_index_and_search_with_index(seeded: None) -> None:
    scan_plan = profile_request("/api/books-search/?q=CAT-000010", explain=True)
    index_plan = profile_request("/api/books-search-indexed/?q=9780000000010", explain=True)
    scan_text = " ".join(line for p in scan_plan.query_plans for line in p["plan"])
    index_text = " ".join(line for p in index_plan.query_plans for line in p["plan"])
    assert "SCAN" in scan_text
    assert "USING INDEX" in index_text or "USING COVERING INDEX" in index_text


def test_authenticated_profile_and_unknown_user(seeded: None) -> None:
    assert profile_request("/api/books-fast/", username="demo").status_code == 200
    with pytest.raises(ProfileError, match="No user named"):
        profile_request("/api/books-fast/", username="nobody")


def test_unsupported_method_is_rejected(seeded: None) -> None:
    with pytest.raises(ProfileError, match="Unsupported method"):
        profile_request("/api/books/", method="TRACE")


def test_server_errors_are_reported_not_raised(seeded: None) -> None:
    report = profile_request("/api/books-search/", method="DELETE")
    assert report.status_code == 405


# ---------------------------------------------------------- the command line


@pytest.fixture(scope="module")
def cli_env(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    db_file = tmp_path_factory.mktemp("cli") / "cli.db"
    env = {**os.environ, "DEMO_DB_PATH": str(db_file)}
    env.pop("DJANGO_SETTINGS_MODULE", None)
    for command in (
        ["migrate", "--noinput", "-v", "0"],
        ["seed_demo", "--authors", "20", "--books", "120", "--reviews", "300", "--users", "5"],
    ):
        subprocess.run(
            [sys.executable, "manage.py", *command],
            cwd=DEMO,
            env=env,
            check=True,
            capture_output=True,
        )
    return env


def run_cli(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--settings", "config.settings",
         "--project-dir", str(DEMO), *args],
        env=env,
        capture_output=True,
        text=True,
    )  # fmt: skip


def test_cli_text_report_flags_n_plus_one(cli_env: dict[str, str]) -> None:
    result = run_cli(cli_env, "--url", "/api/books/")
    assert result.returncode == 0
    assert "Probable N+1:    YES" in result.stdout
    assert "references/n-plus-one.md" in result.stdout


def test_cli_json_report_is_parseable(cli_env: dict[str, str]) -> None:
    result = run_cli(cli_env, "--url", "/api/books-fast/", "--format", "json")
    report = json.loads(result.stdout)
    assert report["status_code"] == 200
    assert report["query_count"] == 2
    assert report["n_plus_one_suspected"] is False


def test_cli_exit_code_2_when_over_budget(cli_env: dict[str, str]) -> None:
    over = run_cli(cli_env, "--url", "/api/books/", "--max-queries", "10")
    within = run_cli(cli_env, "--url", "/api/books-fast/", "--max-queries", "10")
    assert over.returncode == 2
    assert "FAILED" in over.stderr
    assert within.returncode == 0


def test_cli_reports_setup_errors_with_exit_code_1(cli_env: dict[str, str]) -> None:
    bad_json = run_cli(cli_env, "--url", "/api/books/", "--json-body", "{not json")
    bad_user = run_cli(cli_env, "--url", "/api/books/", "--user", "nobody")
    assert bad_json.returncode == 1
    assert bad_user.returncode == 1
    assert "No user named" in bad_user.stderr

    bad_settings = subprocess.run(
        [sys.executable, str(SCRIPT), "--settings", "nope.settings", "--url", "/",
         "--project-dir", str(DEMO)],
        env=cli_env,
        capture_output=True,
        text=True,
    )  # fmt: skip
    assert bad_settings.returncode == 1
    assert "Could not load Django settings" in bad_settings.stderr


def test_cli_expect_status(cli_env: dict[str, str]) -> None:
    good = run_cli(cli_env, "--url", "/api/books-fast/", "--expect-status", "200")
    missing = run_cli(cli_env, "--url", "/api/no-such-endpoint/", "--expect-status", "200")
    assert good.returncode == 0
    assert missing.returncode == 3
    assert "expected 200" in missing.stderr


def test_cli_warns_when_measuring_an_error_response(cli_env: dict[str, str]) -> None:
    result = run_cli(cli_env, "--url", "/api/no-such-endpoint/")
    assert result.returncode == 0
    assert "HTTP 404" in result.stderr
