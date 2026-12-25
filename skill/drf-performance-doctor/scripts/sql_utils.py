"""Helpers for grouping SQL statements that differ only in their parameters."""

from __future__ import annotations

import re

# One pass over the statement. Quoted strings and quoted identifiers are matched
# first so that digits or comment markers inside them are never touched.
_TOKEN = re.compile(
    r"""
    (?P<line_comment>--[^\n]*)
  | (?P<block_comment>/\*.*?\*/)
  | (?P<string>'(?:[^']|'')*')
  | (?P<ident>"(?:[^"]|"")*"|`[^`]*`)
  | (?P<hex>\b0[xX][0-9a-fA-F]+\b)
  | (?P<number>(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?!\w))
    """,
    re.VERBOSE | re.DOTALL,
)

# IN (?, ?, ?) -> IN (?)  so lists of different lengths share one shape.
_IN_LIST = re.compile(r"\bIN\s*\(\s*\?(?:\s*,\s*\?)*\s*\)", re.IGNORECASE)

# VALUES (?, ?), (?, ?), (?, ?) -> VALUES (?, ?)  for bulk inserts.
_ROW_REPEAT = re.compile(r"(\(\?(?:\s*,\s*\?)*\))(?:\s*,\s*\1)+")


def _replace(match: re.Match[str]) -> str:
    kind = match.lastgroup
    if kind in ("line_comment", "block_comment"):
        return " "
    if kind == "ident":
        return match.group(0)
    return "?"


def normalize_sql(sql: str) -> str:
    """Return the "shape" of a SQL statement with literal values replaced by ``?``.

    Two statements that differ only in the values they filter on produce the same
    result, which is how repeated queries (the N+1 pattern) are detected.

    >>> normalize_sql("SELECT * FROM t WHERE id = 42 AND name = 'bob'")
    'SELECT * FROM t WHERE id = ? AND name = ?'
    """
    text = _TOKEN.sub(_replace, sql)
    text = _IN_LIST.sub("IN (?)", text)
    text = _ROW_REPEAT.sub(r"\1", text)
    return re.sub(r"\s+", " ", text).strip()
