import json
from pathlib import Path

import pytest
import scan_static
from scan_static import DEFAULT_EXCLUDES, scan

FIXTURES = Path(__file__).parent / "fixtures"
DEMO_LIBRARY = Path(__file__).parent.parent / "demo_project" / "library"

EXPECTED_COUNTS = {
    "PERF001": 3,
    "PERF002": 3,
    "PERF003": 2,
    "PERF004": 4,
    "PERF005": 3,
    "PERF006": 2,
}


def run_scan(name: str):
    findings, errors, _ = scan([FIXTURES / name])
    assert errors == []
    return findings


@pytest.mark.parametrize("rule", sorted(EXPECTED_COUNTS))
def test_bad_fixture_triggers_only_its_rule(rule: str) -> None:
    findings = run_scan(f"{rule.lower()}_bad.py")
    assert {f.rule for f in findings} == {rule}
    assert len(findings) == EXPECTED_COUNTS[rule]


@pytest.mark.parametrize("rule", sorted(EXPECTED_COUNTS))
def test_ok_fixture_is_clean(rule: str) -> None:
    assert run_scan(f"{rule.lower()}_ok.py") == []


def test_findings_have_a_line_and_confidence() -> None:
    for finding in run_scan("perf004_bad.py"):
        assert finding.line > 0
        assert finding.confidence in {"low", "medium", "high"}
        assert finding.suggestion


def test_perf003_is_info_and_the_others_are_warnings() -> None:
    assert {f.severity for f in run_scan("perf003_bad.py")} == {"info"}
    assert {f.severity for f in run_scan("perf001_bad.py")} == {"warning"}


def test_syntax_errors_are_reported_without_stopping_the_scan() -> None:
    findings, errors, files = scan([FIXTURES / "broken_syntax.py", FIXTURES / "perf004_bad.py"])
    assert len(errors) == 1
    assert "broken_syntax.py" in errors[0]
    assert files == 1
    assert len(findings) == EXPECTED_COUNTS["PERF004"]


def test_serializer_in_another_file_is_resolved(tmp_path: Path) -> None:
    (tmp_path / "serializers.py").write_text(
        "from rest_framework import serializers\n"
        "class OrderSerializer(serializers.ModelSerializer):\n"
        "    customer = CustomerSerializer(read_only=True)\n"
        "class CustomerSerializer(serializers.ModelSerializer):\n"
        "    pass\n"
    )
    (tmp_path / "views.py").write_text(
        "from rest_framework import generics\n"
        "from .serializers import OrderSerializer\n"
        "class OrderList(generics.RetrieveAPIView):\n"
        "    queryset = Order.objects.all()\n"
        "    serializer_class = OrderSerializer\n"
    )
    findings, _, _ = scan([tmp_path])
    assert [f.rule for f in findings] == ["PERF001"]
    assert findings[0].file.endswith("views.py")


def test_default_excludes_skip_migrations_and_virtualenvs(tmp_path: Path) -> None:
    for folder in ("migrations", ".venv"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "bad.py").write_text(
            "def f(qs):\n    items = Order.objects.all()\n    return len(items)\n"
        )
    findings, _, files = scan([tmp_path], DEFAULT_EXCLUDES)
    assert findings == []
    assert files == 0


def test_demo_project_problems_are_found_and_fixed_twins_are_not() -> None:
    findings, _, _ = scan([DEMO_LIBRARY], DEFAULT_EXCLUDES | {"tests"})
    found = {(f.rule, name) for f in findings for name in _class_names(f.message)}
    assert found == {
        ("PERF001", "BookListSlow"),
        ("PERF002", "BookReviewCountSlowSerializer"),
        ("PERF003", "ReviewListUnpaginated"),
        ("PERF006", "AuthorListSlow"),
    }


def _class_names(message: str) -> list[str]:
    return [word.split(".")[0] for word in message.split() if word[:1].isupper()][:1]


# ---------------------------------------------------------------- command line


def test_cli_exit_code_is_1_for_warnings(capsys: pytest.CaptureFixture[str]) -> None:
    assert scan_static.main([str(FIXTURES / "perf004_bad.py")]) == 1
    assert "PERF004" in capsys.readouterr().out


def test_cli_exit_code_is_0_for_clean_code() -> None:
    assert scan_static.main([str(FIXTURES / "perf004_ok.py")]) == 0


def test_cli_info_findings_do_not_fail_by_default() -> None:
    path = str(FIXTURES / "perf003_bad.py")
    assert scan_static.main([path]) == 0
    assert scan_static.main([path, "--fail-on", "info"]) == 1


def test_cli_fail_on_never() -> None:
    assert scan_static.main([str(FIXTURES / "perf004_bad.py"), "--fail-on", "never"]) == 0


def test_cli_select_and_ignore() -> None:
    path = str(FIXTURES / "perf004_bad.py")
    assert scan_static.main([path, "--ignore", "PERF004"]) == 0
    assert scan_static.main([path, "--select", "PERF001,PERF002"]) == 0
    assert scan_static.main([path, "--select", "perf004"]) == 1


def test_cli_json_output(capsys: pytest.CaptureFixture[str]) -> None:
    scan_static.main([str(FIXTURES / "perf005_bad.py"), "--format", "json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["files_scanned"] == 1
    assert len(payload["findings"]) == EXPECTED_COUNTS["PERF005"]
    assert {"rule", "severity", "file", "line", "message", "suggestion", "confidence"} <= set(
        payload["findings"][0]
    )


def test_cli_rejects_unknown_rules_and_missing_paths(capsys: pytest.CaptureFixture[str]) -> None:
    assert scan_static.main([str(FIXTURES), "--select", "PERF999"]) == 2
    assert scan_static.main(["no/such/folder"]) == 2
    assert "error" in capsys.readouterr().err
