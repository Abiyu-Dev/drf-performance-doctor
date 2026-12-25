#!/usr/bin/env python3
"""Scan Python source for common Django REST Framework performance mistakes.

Usage:

    python scan_static.py path/to/project [more paths] [--format json]

The scanner reads source code with the ``ast`` module and never imports or runs
it. It cannot see settings, the database, or runtime data, so every rule is a
heuristic. Each finding carries a confidence level. Confirm a finding by
measuring with query_profile.py before changing code.

Exit codes: 0 nothing at or above --fail-on, 1 findings at or above it, 2 usage error.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_EXCLUDES = {
    ".git", ".venv", "venv", "env", ".tox", "node_modules", "__pycache__",
    "site-packages", "migrations", "build", "dist",
}  # fmt: skip

SEVERITY_ORDER = {"info": 0, "warning": 1}

RULE_TITLES = {
    "PERF001": "Nested serializer without select_related/prefetch_related in the view",
    "PERF002": "SerializerMethodField runs a query for every object",
    "PERF003": "List view without pagination_class",
    "PERF004": "len() or truthiness test on a queryset",
    "PERF005": "Database query inside a loop",
    "PERF006": "Relation field serialized from a queryset without prefetching",
}

# Methods that return another queryset (used to recognise queryset expressions).
QUERYSET_METHODS = {
    "all", "filter", "exclude", "order_by", "select_related", "prefetch_related",
    "annotate", "distinct", "only", "defer", "values", "values_list", "reverse",
    "union", "none", "select_for_update", "using",
}  # fmt: skip

# Methods on a related manager or queryset that hit the database when called.
ORM_CALL_METHODS = {
    "count", "all", "exists", "first", "last", "filter", "exclude", "aggregate",
    "get", "order_by", "values", "values_list", "earliest", "latest",
}  # fmt: skip

RELATION_FIELD_CLASSES = {"StringRelatedField", "SlugRelatedField", "HyperlinkedRelatedField"}
LIST_VIEW_BASES = {"ListAPIView", "ListCreateAPIView", "ModelViewSet", "ReadOnlyModelViewSet",
                   "ListModelMixin"}  # fmt: skip


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    file: str
    line: int
    message: str
    suggestion: str
    confidence: str


@dataclass
class ClassInfo:
    name: str
    file: str
    node: ast.ClassDef
    bases: list[str]


# --------------------------------------------------------------------------- helpers


def base_name(node: ast.expr) -> str:
    """Last name in a dotted expression: ``serializers.ModelSerializer`` -> ModelSerializer."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Call):
        return base_name(node.func)
    if isinstance(node, ast.Subscript):
        return base_name(node.value)
    return ""


def iter_scope(node: ast.AST) -> Iterator[ast.AST]:
    """Yield the nodes of one scope without entering nested functions, classes or lambdas."""
    stack = list(ast.iter_child_nodes(node))
    while stack:
        current = stack.pop()
        yield current
        if isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
            continue
        stack.extend(ast.iter_child_nodes(current))


def attribute_chain(node: ast.expr) -> list[str]:
    """Attribute names along a call chain, outermost first.

    ``Book.objects.filter(x).count()`` -> ["count", "filter", "objects"]
    """
    names: list[str] = []
    current: ast.expr = node
    while True:
        if isinstance(current, ast.Call):
            current = current.func
        elif isinstance(current, ast.Attribute):
            names.append(current.attr)
            current = current.value
        else:
            return names


def chain_root(node: ast.expr) -> str | None:
    """Name at the very start of a call chain, if it starts with a plain name."""
    current: ast.expr = node
    while isinstance(current, ast.Call | ast.Attribute):
        current = current.func if isinstance(current, ast.Call) else current.value
    return current.id if isinstance(current, ast.Name) else None


def has_manager(chain: list[str]) -> bool:
    """True if the chain goes through a model manager or a related manager."""
    return any(
        name in {"objects", "queryset", "get_queryset", "filter_queryset"} or name.endswith("_set")
        for name in chain
    )


def looks_like_queryset(node: ast.expr, queryset_names: set[str]) -> bool:
    """Heuristic: does this expression evaluate to a Django queryset?"""
    if isinstance(node, ast.Name):
        return node.id in queryset_names
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        if node.func.attr not in QUERYSET_METHODS:
            return False
        chain = attribute_chain(node)
        return has_manager(chain) or chain_root(node) in queryset_names
    return False


def is_orm_call(node: ast.Call) -> bool:
    """Heuristic: is this call a database query on a manager or related manager?"""
    return isinstance(node.func, ast.Attribute) and has_manager(attribute_chain(node))


def outermost_calls(calls: list[ast.Call]) -> list[ast.Call]:
    """Drop calls that are only links inside a longer chain of the same list."""
    covered: set[int] = set()
    for call in calls:
        current: ast.expr = call.func
        while isinstance(current, ast.Call | ast.Attribute):
            if isinstance(current, ast.Call):
                covered.add(id(current))
                current = current.func
            else:
                current = current.value
    return [call for call in calls if id(call) not in covered]


def collect_queryset_names(nodes: list[ast.AST]) -> set[str]:
    """Names assigned from queryset-looking expressions within one scope."""
    names: set[str] = set()
    for _ in range(3):  # a few passes so qs2 = qs1.filter(...) is picked up
        for node in nodes:
            if isinstance(node, ast.Assign) and looks_like_queryset(node.value, names):
                names.update(t.id for t in node.targets if isinstance(t, ast.Name))
            elif (
                isinstance(node, ast.AnnAssign)
                and node.value is not None
                and isinstance(node.target, ast.Name)
                and looks_like_queryset(node.value, names)
            ):
                names.add(node.target.id)
    return names


# ------------------------------------------------------------- single-scope rules


def check_len_and_truthiness(file: str, scope: ast.AST) -> list[Finding]:
    """PERF004: len(qs) where qs.count() works, and ``if qs:`` where qs.exists() works."""
    nodes = list(iter_scope(scope))
    names = collect_queryset_names(nodes)
    findings: list[Finding] = []
    for node in nodes:
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "len"
            and len(node.args) == 1
            and looks_like_queryset(node.args[0], names)
        ):
            findings.append(
                Finding(
                    "PERF004", "warning", file, node.lineno,
                    "len() on a queryset loads every row into memory just to count them.",
                    "Use queryset.count(). If you iterate the same queryset afterwards, "
                    "len() is fine because the rows are already cached.",
                    "medium",
                )
            )  # fmt: skip
        if isinstance(node, ast.If | ast.While | ast.IfExp):
            test = node.test
            while isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
                test = test.operand
            if looks_like_queryset(test, names):
                findings.append(
                    Finding(
                        "PERF004", "warning", file, node.lineno,
                        "Testing a queryset for truthiness loads every row to answer yes or no.",
                        "Use queryset.exists(). If you iterate the same queryset afterwards, "
                        "the truthiness test is fine because the rows are then cached.",
                        "medium",
                    )
                )  # fmt: skip
    return findings


def _loop_bodies(nodes: list[ast.AST]) -> Iterator[list[ast.AST]]:
    """Yield the parts of each loop or comprehension that run once per item."""
    for node in nodes:
        if isinstance(node, ast.For | ast.AsyncFor | ast.While):
            yield [*node.body, *node.orelse]
        elif isinstance(node, ast.ListComp | ast.SetComp | ast.GeneratorExp):
            parts: list[ast.AST] = [node.elt]
            yield from _comprehension_parts(node.generators, parts)
        elif isinstance(node, ast.DictComp):
            parts = [node.key, node.value]
            yield from _comprehension_parts(node.generators, parts)


def _comprehension_parts(
    generators: list[ast.comprehension], parts: list[ast.AST]
) -> Iterator[list[ast.AST]]:
    # The first iterable runs once. Later iterables and every condition run per item.
    for index, generator in enumerate(generators):
        parts.extend(generator.ifs)
        if index > 0:
            parts.append(generator.iter)
    yield parts


def check_query_in_loop(file: str, scope: ast.AST) -> list[Finding]:
    """PERF005: a database call that runs once per loop iteration."""
    nodes = list(iter_scope(scope))
    seen: set[int] = set()
    findings: list[Finding] = []
    for body in _loop_bodies(nodes):
        calls = [
            inner
            for part in body
            for inner in ast.walk(part)
            if isinstance(inner, ast.Call) and is_orm_call(inner)
        ]
        for call in outermost_calls(calls):
            if id(call) in seen:
                continue
            seen.add(id(call))
            findings.append(
                Finding(
                    "PERF005", "warning", file, call.lineno,
                    "A database query runs on every pass of a loop.",
                    "Fetch what you need before the loop with select_related, "
                    "prefetch_related, an annotation, or one filter(id__in=...) query. "
                    "Use bulk_create or bulk_update for writes.",
                    "medium",
                )
            )  # fmt: skip
    return findings


# ------------------------------------------------------------------ project index


class ProjectIndex:
    """Every class found in the scanned files, so views can be matched to serializers."""

    def __init__(self) -> None:
        self.classes: dict[str, ClassInfo] = {}

    def add(self, file: str, tree: ast.Module) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                bases = [base_name(b) for b in node.bases]
                self.classes[node.name] = ClassInfo(node.name, file, node, bases)

    def lineage(self, name: str) -> list[str]:
        """The class itself, then its bases, depth first. Unknown bases are kept as names."""
        order: list[str] = []
        stack = [name]
        while stack:
            current = stack.pop(0)
            if current in order:
                continue
            order.append(current)
            info = self.classes.get(current)
            if info:
                stack = info.bases + stack
        return order

    def is_serializer(self, name: str) -> bool:
        return any(n.endswith("Serializer") for n in self.lineage(name))

    def is_view(self, name: str) -> bool:
        return any(n.endswith(("View", "ViewSet")) for n in self.lineage(name))

    def class_attribute(self, name: str, attribute: str) -> ast.expr | None:
        """Value assigned to ``attribute`` in the class body, searching base classes."""
        for cls in self.lineage(name):
            info = self.classes.get(cls)
            if info is None:
                continue
            for stmt in info.node.body:
                if isinstance(stmt, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id == attribute for t in stmt.targets
                ):
                    return stmt.value
        return None

    def method(self, name: str, method: str) -> ast.FunctionDef | None:
        for cls in self.lineage(name):
            info = self.classes.get(cls)
            if info is None:
                continue
            for stmt in info.node.body:
                if isinstance(stmt, ast.FunctionDef) and stmt.name == method:
                    return stmt
        return None


@dataclass
class SerializerTraits:
    nested: list[str]  # human readable reasons, e.g. "field 'author' is a nested serializer"
    relation_fields: list[str]


def serializer_traits(index: ProjectIndex, name: str) -> SerializerTraits:
    """Find fields that follow relations, including those inherited from known bases."""
    nested: list[str] = []
    relations: list[str] = []
    for cls in index.lineage(name):
        info = index.classes.get(cls)
        if info is None:
            continue
        for stmt in info.node.body:
            if isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                targets = [t.id for t in stmt.targets if isinstance(t, ast.Name)]
                field_name = targets[0] if targets else "?"
                call = stmt.value
                kind = base_name(call.func)
                keywords = {kw.arg: kw.value for kw in call.keywords if kw.arg}
                source = keywords.get("source")
                many = keywords.get("many")
                if kind.endswith("Serializer"):
                    nested.append(f"field '{field_name}' is a nested serializer ({kind})")
                elif isinstance(source, ast.Constant) and "." in str(source.value):
                    nested.append(f"field '{field_name}' reads source='{source.value!s}'")
                elif kind in RELATION_FIELD_CLASSES or (
                    kind == "PrimaryKeyRelatedField"
                    and isinstance(many, ast.Constant)
                    and many.value is True
                ):
                    relations.append(f"{field_name} ({kind})")
            if isinstance(stmt, ast.ClassDef) and stmt.name == "Meta":
                for item in stmt.body:
                    if (
                        isinstance(item, ast.Assign)
                        and any(isinstance(t, ast.Name) and t.id == "depth" for t in item.targets)
                        and isinstance(item.value, ast.Constant)
                        and isinstance(item.value.value, int)
                        and item.value.value > 0
                    ):
                        nested.append(f"Meta.depth = {item.value.value}")
    return SerializerTraits(nested, relations)


def queryset_source(index: ProjectIndex, view: str) -> str | None:
    """Source text of the view's queryset definition, or None if it cannot be found."""
    parts: list[str] = []
    attribute = index.class_attribute(view, "queryset")
    if attribute is not None:
        parts.append(ast.unparse(attribute))
    getter = index.method(view, "get_queryset")
    if getter is not None:
        parts.append(ast.unparse(getter))
    return "\n".join(parts) if parts else None


# --------------------------------------------------------------- class-based rules


def check_serializer_method_fields(index: ProjectIndex, info: ClassInfo) -> list[Finding]:
    """PERF002: SerializerMethodField methods that query the database."""
    findings: list[Finding] = []
    for stmt in info.node.body:
        if not (isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call)):
            continue
        if base_name(stmt.value.func) != "SerializerMethodField":
            continue
        targets = [t.id for t in stmt.targets if isinstance(t, ast.Name)]
        if not targets:
            continue
        method_name = f"get_{targets[0]}"
        for kw in stmt.value.keywords:
            if kw.arg == "method_name" and isinstance(kw.value, ast.Constant):
                method_name = str(kw.value.value)
        method = next(
            (m for m in info.node.body if isinstance(m, ast.FunctionDef) and m.name == method_name),
            None,
        )
        if method is None or len(method.args.args) < 2:
            continue
        instance_name = method.args.args[1].arg
        offending = _first_query_in_method(method, instance_name)
        if offending is not None:
            findings.append(
                Finding(
                    "PERF002", "warning", info.file, offending.lineno,
                    f"{info.name}.{method_name}() runs a query for every serialized object: "
                    f"{ast.unparse(offending)[:70]}",
                    "Compute the value in the view's queryset with annotate() "
                    "(Count, Sum, Exists) or prefetch the relation and read it from memory.",
                    "medium",
                )
            )  # fmt: skip
    return findings


def _first_query_in_method(method: ast.FunctionDef, instance_name: str) -> ast.Call | None:
    calls = [n for n in ast.walk(method) if isinstance(n, ast.Call)]
    for call in sorted(outermost_calls(calls), key=lambda c: c.lineno):
        if not isinstance(call.func, ast.Attribute):
            continue
        if is_orm_call(call):
            return call
        receiver = call.func.value
        rooted_on_instance = chain_root(receiver) == instance_name
        if (
            call.func.attr in ORM_CALL_METHODS
            and rooted_on_instance
            and not isinstance(receiver, ast.Name)
        ):
            return call
    return None


def check_view(index: ProjectIndex, info: ClassInfo) -> list[Finding]:
    """PERF001, PERF003, PERF006: rules that need both a view and its serializer."""
    findings: list[Finding] = []
    lineage = set(index.lineage(info.name))

    if lineage & LIST_VIEW_BASES:
        pagination = index.class_attribute(info.name, "pagination_class")
        unpaginated = pagination is None or (
            isinstance(pagination, ast.Constant) and pagination.value is None
        )
        if unpaginated:
            findings.append(
                Finding(
                    "PERF003", "info", info.file, info.node.lineno,
                    f"{info.name} is a list view with no pagination_class, so every row is "
                    "serialized in one response.",
                    "Set pagination_class on the view, or DEFAULT_PAGINATION_CLASS in settings. "
                    "Ignore this finding if settings already paginate every list.",
                    "low",
                )
            )  # fmt: skip

    serializer_ref = index.class_attribute(info.name, "serializer_class")
    queryset = queryset_source(index, info.name)
    if serializer_ref is None or queryset is None:
        return findings
    serializer = base_name(serializer_ref)
    if serializer not in index.classes or not index.is_serializer(serializer):
        return findings

    traits = serializer_traits(index, serializer)
    joined = "select_related" in queryset or "prefetch_related" in queryset
    trimmed = joined or ".only(" in queryset or ".defer(" in queryset

    if traits.nested and not joined:
        findings.append(
            Finding(
                "PERF001", "warning", info.file, info.node.lineno,
                f"{info.name} uses {serializer}, where {traits.nested[0]}, but its queryset "
                "has no select_related or prefetch_related.",
                "Add select_related() for foreign keys and one-to-one fields, "
                "prefetch_related() for reverse and many-to-many relations.",
                "medium",
            )
        )  # fmt: skip
    if traits.relation_fields and not trimmed:
        findings.append(
            Finding(
                "PERF006", "warning", info.file, info.node.lineno,
                f"{info.name} uses {serializer} with relation field {traits.relation_fields[0]} "
                "over a plain queryset (no select_related, prefetch_related, only or defer).",
                "Prefetch the relation in the queryset, or use a field that does not need "
                "the related rows.",
                "medium",
            )
        )  # fmt: skip
    return findings


# ------------------------------------------------------------------------ driver


def iter_python_files(paths: list[Path], excludes: set[str]) -> Iterator[Path]:
    for path in paths:
        if path.is_file() and path.suffix == ".py":
            yield path
        elif path.is_dir():
            for candidate in sorted(path.rglob("*.py")):
                relative_parts = set(candidate.relative_to(path).parts[:-1])
                if not relative_parts & excludes:
                    yield candidate


def scan(
    paths: list[Path], excludes: set[str] | None = None
) -> tuple[list[Finding], list[str], int]:
    """Scan files and return (findings, error messages, number of files scanned)."""
    excludes = DEFAULT_EXCLUDES if excludes is None else excludes
    trees: list[tuple[str, ast.Module]] = []
    errors: list[str] = []
    for path in iter_python_files(paths, excludes):
        try:
            trees.append((str(path), ast.parse(path.read_text(encoding="utf-8"))))
        except (SyntaxError, UnicodeDecodeError) as exc:
            errors.append(f"{path}: could not parse ({exc.__class__.__name__})")

    index = ProjectIndex()
    for file, tree in trees:
        index.add(file, tree)

    findings: list[Finding] = []
    for file, tree in trees:
        scopes: list[ast.AST] = [tree]
        scopes += [
            n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
        ]
        for scope in scopes:
            findings += check_len_and_truthiness(file, scope)
            findings += check_query_in_loop(file, scope)
    for info in index.classes.values():
        if index.is_serializer(info.name):
            findings += check_serializer_method_fields(index, info)
        if index.is_view(info.name):
            findings += check_view(index, info)

    unique = sorted(set(findings), key=lambda f: (f.file, f.line, f.rule, f.message))
    return unique, errors, len(trees)


def format_text(findings: list[Finding], errors: list[str], files: int) -> str:
    lines: list[str] = []
    for f in findings:
        lines.append(f"{f.file}:{f.line}: {f.rule} [{f.severity}] {f.message}")
        lines.append(f"    confidence: {f.confidence}. {f.suggestion}")
    warnings = sum(1 for f in findings if f.severity == "warning")
    infos = len(findings) - warnings
    lines.append(
        f"\n{len(findings)} finding(s) ({warnings} warning, {infos} info) in {files} file(s)."
    )
    lines += [f"note: {e}" for e in errors]
    return "\n".join(lines)


def parse_rule_list(values: list[str] | None) -> set[str]:
    rules: set[str] = set()
    for value in values or []:
        rules.update(part.strip().upper() for part in value.split(",") if part.strip())
    return rules


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Heuristic scanner for Django REST Framework performance mistakes."
    )
    parser.add_argument("paths", nargs="+", type=Path, help="Files or folders to scan")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--select", action="append", help="Only these rule ids (comma separated)")
    parser.add_argument("--ignore", action="append", help="Skip these rule ids (comma separated)")
    parser.add_argument(
        "--fail-on",
        choices=["warning", "info", "never"],
        default="warning",
        help="Lowest severity that makes the exit code 1 (default: warning)",
    )
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Extra folder name to skip (repeatable). Defaults: "
        + ", ".join(sorted(DEFAULT_EXCLUDES)),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    selected = parse_rule_list(args.select)
    ignored = parse_rule_list(args.ignore)
    unknown = (selected | ignored) - set(RULE_TITLES)
    if unknown:
        print(f"error: unknown rule id(s): {', '.join(sorted(unknown))}", file=sys.stderr)
        return 2
    missing = [str(p) for p in args.paths if not p.exists()]
    if missing:
        print(f"error: path not found: {', '.join(missing)}", file=sys.stderr)
        return 2

    findings, errors, files = scan(args.paths, DEFAULT_EXCLUDES | set(args.exclude))
    findings = [
        f for f in findings if (not selected or f.rule in selected) and f.rule not in ignored
    ]

    if args.format == "json":
        payload = {
            "files_scanned": files,
            "findings": [asdict(f) for f in findings],
            "errors": errors,
        }
        print(json.dumps(payload, indent=2))
    else:
        print(format_text(findings, errors, files))

    if args.fail_on == "never":
        return 0
    threshold = SEVERITY_ORDER[args.fail_on]
    return 1 if any(SEVERITY_ORDER[f.severity] >= threshold for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
