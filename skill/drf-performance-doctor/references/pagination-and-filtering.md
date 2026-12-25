# Pagination and filtering

Contents: why paginate, choosing a paginator, ordering, page size, filtering in the database,
searching, what to measure.

## Symptom of a missing paginator

- The URL has no `page` parameter and returns every row.
- Query count is low (often 1) but the response is large and slow. On the demo project,
  `/api/reviews/` runs 1 query and returns 647,829 bytes for 10,000 rows. The paginated twin runs
  2 queries and returns 3,125 bytes.

## Fix

Set a default in settings:

```python
REST_FRAMEWORK = {
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
}
```

or set `pagination_class` on a view. Adding pagination to an endpoint that returned a bare list
changes the response shape (it becomes an object with `count`, `next`, `previous`, `results`).
That is a breaking change for clients. Say so, update tests, and consider versioning.

## Choosing a paginator

| Paginator | Good for | Cost |
|---|---|---|
| `PageNumberPagination` | Most APIs, UIs with page numbers | A `COUNT(*)` on every request, which can be slow on very large tables |
| `LimitOffsetPagination` | Clients that choose offset and limit | Large offsets get slower because the database still walks past the skipped rows, plus a count query |
| `CursorPagination` | Feeds and very large tables | No total count, no jumping to page N, needs a stable ordering field (usually an indexed timestamp or id) |

Pick `CursorPagination` only when the client does not need page numbers or totals.

## Ordering

Paginated querysets need a deterministic order. Without it, DRF warns with
`UnorderedObjectListWarning` and consecutive pages can repeat or skip rows. Set `Meta.ordering` on
the model, or call `.order_by(...)` in the view. Remember that `Meta.ordering` is ignored for
queries that use GROUP BY (see `queryset-optimization.md`).

## Page size

- Keep `page_size` modest (tens, not thousands).
- If clients may pick a size, set `max_page_size` so a single request cannot ask for everything.

## Filtering in the database

Filter with `queryset.filter(...)`, not by loading rows and filtering in Python.

- The filtered and sorted columns should be indexed if tables are large (`indexes.md`).
- `__icontains` and `__contains` compile to `LIKE '%text%'` patterns, which cannot use a normal
  B-tree index. On big tables consider prefix matching (`__startswith`, which can use an index in some
  databases and configurations), a database full-text search feature, or a search engine. Measure with
  `--explain` before deciding.
- With `django-filter`, restrict which fields can be filtered (`filterset_fields`) so clients cannot
  trigger scans on unindexed columns.
- Do not call `len(queryset)` or `list(queryset)` before paginating. Hand the queryset to the paginator.

## Measure

```bash
python <skill>/scripts/query_profile.py --settings config.settings --url "/api/reviews/"
python <skill>/scripts/query_profile.py --settings config.settings --url "/api/reviews/?page=1"
```

Compare `Response size`. Also compare with and without realistic filters.
