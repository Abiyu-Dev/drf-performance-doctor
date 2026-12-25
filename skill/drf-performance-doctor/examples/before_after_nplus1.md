# Example: measured before and after

These numbers come from running `scripts/query_profile.py` against the bundled `demo_project`.

Environment: Python 3.12.3, Django 6.1.4, Django REST Framework 3.18.3, SQLite 3.45.1.
Data: `python manage.py seed_demo` with its defaults (200 authors, 2,000 books, 10,000 reviews,
seed 42). Page size 50. Each endpoint was measured three times, and query counts and response
sizes were identical on every run. Wall time varies by machine, so treat the milliseconds as rough
(they are the middle value of three runs, taken in-process against a local SQLite file, where a query
costs very little).

| Endpoint | Queries | Response bytes | Wall time (ms) | Cause and fix |
|---|---|---|---|---|
| `/api/books/` | 102 | 8,038 | ~52 | Nested author and publisher serializers, no join |
| `/api/books-fast/` | 2 | 8,043 | ~25 | `select_related("author", "publisher")` |
| `/api/authors/` | 52 | 12,312 | ~49 | `StringRelatedField(many=True)` over a reverse relation |
| `/api/authors-fast/` | 3 | 12,317 | ~31 | `prefetch_related("books")` |
| `/api/books-counts/` | 52 | 2,789 | ~39 | `SerializerMethodField` calling `obj.reviews.count()` |
| `/api/books-counts-fast/` | 2 | 2,794 | ~28 | `annotate(review_count=Count("reviews")).order_by("id")` |
| `/api/reviews/` | 1 | 647,829 | ~143 | No pagination: 10,000 rows in one response |
| `/api/reviews-paged/` | 2 | 3,125 | ~23 | `pagination_class` set |

The 5-byte difference in size between a slow endpoint and its fast twin is the length of the
`next` link, which contains the URL. The data is identical (the test suite checks this).

Index lookup, from `--explain`:

| Endpoint | Plan for the main SELECT |
|---|---|
| `/api/books-search/?q=CAT-001500` (no index) | `SCAN library_book` |
| `/api/books-search-indexed/?q=9780000001500` (`db_index=True`) | `SEARCH library_book USING INDEX library_book_isbn_...` |

## What the profiler printed for the slow books endpoint

```
Endpoint:        GET /api/books/
Status:          200
Queries:         102
Exact repeats:   37
Same shape, different parameters: 61
Probable N+1:    YES (a query shape repeating more than 5 times)

Most repeated query shapes:
    50x  SELECT "library_author"."id", "library_author"."name" FROM "library_author" WHERE "library_author"."id" = ? LIMIT ?
    50x  SELECT "library_publisher"."id", "library_publisher"."name" FROM "library_publisher" WHERE "library_publisher"."id" = ? LIMIT ?
```

One count query, one query for the 50 books, then one author query and one publisher query for every
book: 1 + 1 + 50 + 50 = 102. "Exact repeats" are authors that appear on several of the 50 books and are
fetched again each time.

## The fix

```python
# before
class BookListSlow(generics.ListAPIView):
    queryset = Book.objects.all()
    serializer_class = BookNestedSerializer


# after
class BookListFast(generics.ListAPIView):
    queryset = Book.objects.select_related("author", "publisher")
    serializer_class = BookNestedSerializer
```

The serializer did not change. The view decides how the related objects are loaded.

## What these numbers do not show

- Real-world latency. A local SQLite file answers a query in microseconds. With a database on another
  machine each query also pays a network round trip, so the gap in production is usually larger.
  That was not measured here.
- Behavior with other databases, other data sizes or concurrent traffic.
