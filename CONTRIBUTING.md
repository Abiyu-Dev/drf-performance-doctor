# Contributing

Thanks for helping. This project is small on purpose, so changes are easy to review.

## Set up

```bash
git clone https://github.com/Abiyu-Dev/drf-performance-doctor.git
cd drf-performance-doctor
python -m venv .venv
.venv\Scripts\activate        # macOS and Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
```

Run all checks before opening a pull request:

```bash
ruff check .
ruff format --check .
mypy
pytest
```

## What makes a good contribution

**A new scanner rule.** Add it to `scan_static.py` with a rule id, a severity (`info` or `warning`),
a confidence level and a suggestion. Add two fixture files to `tests/fixtures/`: one that must trigger
the rule and one that must not. Document the rule and its known false positives in `README.md` and
`SKILL.md`.

**A profiler change.** Keep the analysis code in functions that can be tested without Django
(`analyze_queries` is the model). Add tests for the new behavior.

**A reference document change.** Every claim should be accurate and state its trade-offs. If you
include numbers, measure them, and note the environment (versions and data size). If you are not sure
something is true in all cases, say when it is not.

**A false positive or false negative report.** Open an issue with the smallest code that shows it.

## Guidelines

- Keep scripts standard-library only, except for the parts that must use Django.
- Type hints and short docstrings on every function. Comments explain why, not what.
- Do not add dependencies without a good reason.
- Do not claim a speedup you did not measure.
- Update `CHANGELOG.md` under "Unreleased".

## Commit messages

Use conventional style: `feat:`, `fix:`, `docs:`, `test:`, `chore:`.

## Conduct

By taking part you agree to follow `CODE_OF_CONDUCT.md`.
