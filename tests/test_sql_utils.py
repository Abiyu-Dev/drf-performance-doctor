import pytest
from sql_utils import normalize_sql


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("SELECT * FROM t WHERE id = 42", "SELECT * FROM t WHERE id = ?"),
        ("SELECT * FROM t WHERE id = -7", "SELECT * FROM t WHERE id = ?"),
        ("SELECT * FROM t WHERE price > 3.14", "SELECT * FROM t WHERE price > ?"),
        ("SELECT * FROM t WHERE x = 1e-3", "SELECT * FROM t WHERE x = ?"),
        ("SELECT * FROM t WHERE name = 'bob'", "SELECT * FROM t WHERE name = ?"),
        ("SELECT * FROM t WHERE x IS NULL", "SELECT * FROM t WHERE x IS NULL"),
        ("SELECT * FROM t WHERE flag = 0x1F", "SELECT * FROM t WHERE flag = ?"),
    ],
)
def test_replaces_literals(raw: str, expected: str) -> None:
    assert normalize_sql(raw) == expected


def test_digits_inside_strings_are_not_left_behind() -> None:
    assert normalize_sql("SELECT 1 WHERE a = 'room 101 -- not a comment'") == "SELECT ? WHERE a = ?"


def test_escaped_quotes_stay_inside_one_string() -> None:
    assert normalize_sql("SELECT * FROM t WHERE n = 'it''s 5'") == "SELECT * FROM t WHERE n = ?"


def test_digits_in_identifiers_are_kept() -> None:
    sql = 'SELECT "t1"."col2", T3.id FROM "library_book" T3 WHERE T3.id = 5'
    assert normalize_sql(sql) == 'SELECT "t1"."col2", T3.id FROM "library_book" T3 WHERE T3.id = ?'


def test_quoted_identifier_starting_with_digit_is_kept() -> None:
    assert normalize_sql('SELECT "1abc" FROM t WHERE a = 1') == 'SELECT "1abc" FROM t WHERE a = ?'


def test_in_lists_of_any_length_share_one_shape() -> None:
    short = normalize_sql("SELECT * FROM t WHERE id IN (1, 2)")
    long = normalize_sql("SELECT * FROM t WHERE id IN (1, 2, 3, 4, 5)")
    assert short == long == "SELECT * FROM t WHERE id IN (?)"


def test_not_in_and_string_lists() -> None:
    assert normalize_sql("WHERE a NOT IN ('x', 'y', 'z')") == "WHERE a NOT IN (?)"


def test_subquery_in_is_left_alone() -> None:
    sql = "SELECT * FROM t WHERE id IN (SELECT id FROM u WHERE n = 3)"
    assert normalize_sql(sql) == "SELECT * FROM t WHERE id IN (SELECT id FROM u WHERE n = ?)"


def test_bulk_insert_rows_collapse() -> None:
    sql = "INSERT INTO t (a, b) VALUES (1, 'x'), (2, 'y'), (3, 'z')"
    assert normalize_sql(sql) == "INSERT INTO t (a, b) VALUES (?, ?)"


def test_comments_are_removed() -> None:
    sql = "SELECT 1 -- trailing note\nFROM t /* block 99 */ WHERE a = 2"
    assert normalize_sql(sql) == "SELECT ? FROM t WHERE a = ?"


def test_whitespace_is_collapsed() -> None:
    assert normalize_sql("SELECT  *\n  FROM   t\tWHERE id = 1 ") == "SELECT * FROM t WHERE id = ?"


def test_same_shape_different_parameters_match() -> None:
    first = normalize_sql('SELECT * FROM "library_author" WHERE "id" = 17 LIMIT 21')
    second = normalize_sql('SELECT * FROM "library_author" WHERE "id" = 902 LIMIT 21')
    assert first == second
