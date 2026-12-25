"""Correctness tests for the demo endpoints.

A slow endpoint and its fast twin must return identical data. The fixes change how
many queries run, never what the API returns.
"""

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

from library.models import Book

PAIRS = [
    ("/api/books/", "/api/books-fast/"),
    ("/api/authors/", "/api/authors-fast/"),
    ("/api/books-counts/", "/api/books-counts-fast/"),
]


def get_json(url: str) -> dict:
    response = APIClient().get(url)
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(("slow", "fast"), PAIRS)
def test_fast_twin_returns_the_same_data(seeded: None, slow: str, fast: str) -> None:
    slow_body = get_json(slow)
    fast_body = get_json(fast)
    # The "next" link contains the URL, which differs by design.
    assert slow_body["count"] == fast_body["count"]
    assert slow_body["results"] == fast_body["results"]


def test_lists_are_paginated_to_50(seeded: None) -> None:
    body = get_json("/api/books/")
    assert body["count"] == 120
    assert len(body["results"]) == 50
    assert body["next"].endswith("/api/books/?page=2")


def test_book_shape_includes_nested_author_and_publisher(seeded: None) -> None:
    first = get_json("/api/books-fast/")["results"][0]
    assert set(first) == {"id", "title", "author", "publisher", "published_year", "price"}
    assert set(first["author"]) == {"id", "name"}


def test_review_count_matches_the_database(seeded: None) -> None:
    results = get_json("/api/books-counts-fast/")["results"]
    for row in results[:5]:
        assert row["review_count"] == Book.objects.get(pk=row["id"]).reviews.count()


def test_reviews_unpaginated_is_a_list_and_paged_is_a_page(seeded: None) -> None:
    everything = APIClient().get("/api/reviews/").json()
    page = get_json("/api/reviews-paged/")
    assert isinstance(everything, list)
    assert len(everything) == 300
    assert page["count"] == 300
    assert len(page["results"]) == 50


def test_both_searches_find_the_same_book(seeded: None) -> None:
    by_catalog = get_json("/api/books-search/?q=CAT-000010")
    by_isbn = get_json("/api/books-search-indexed/?q=9780000000010")
    assert by_catalog["count"] == by_isbn["count"] == 1
    assert by_catalog["results"] == by_isbn["results"]


def test_search_without_a_match_is_empty(seeded: None) -> None:
    assert get_json("/api/books-search/?q=nothing")["count"] == 0


def test_seed_is_repeatable_and_does_not_duplicate(db: None) -> None:
    call_command("seed_demo", books=10, reviews=10, authors=3, users=2, verbosity=0)
    assert Book.objects.count() == 10
    call_command("seed_demo", books=10, reviews=10, authors=3, users=2, verbosity=0)
    assert Book.objects.count() == 10
    call_command("seed_demo", books=7, reviews=5, authors=3, users=2, force=True, verbosity=0)
    assert Book.objects.count() == 7
