# Demo project

A small Django REST Framework project that exists to give `drf-performance-doctor` something to
measure. Several endpoints are slow on purpose. Do not deploy it.

## Run it

```bash
pip install -r ../requirements-dev.txt
python manage.py migrate
python manage.py seed_demo            # 200 authors, 2,000 books, 10,000 reviews
python manage.py runserver
```

`seed_demo --force` recreates the data. All counts have options (`--books`, `--reviews`, ...), and
`--seed` makes the data repeatable. Set `DEMO_DB_PATH` to use a different SQLite file.

## The deliberate problems

Every slow endpoint has a fast twin that returns the same data.

| Slow endpoint | Problem | Fast twin | Fix |
|---|---|---|---|
| `/api/books/` | N+1 on author and publisher (nested serializers) | `/api/books-fast/` | `select_related` |
| `/api/authors/` | N+1 on the reverse relation `books` | `/api/authors-fast/` | `prefetch_related` |
| `/api/books-counts/` | One COUNT query per book (`SerializerMethodField`) | `/api/books-counts-fast/` | `annotate(Count)` |
| `/api/reviews/` | No pagination: all 10,000 rows in one response | `/api/reviews-paged/` | `pagination_class` |
| `/api/books-search/?q=CAT-000010` | Filters on a column without an index | `/api/books-search-indexed/?q=9780000000010` | `db_index=True` (compare with `--explain`) |

Lists are paginated at 50 rows per page, except `/api/reviews/`.

## Measure them

```bash
python ../skill/drf-performance-doctor/scripts/query_profile.py \
    --settings config.settings --url /api/books/
python ../skill/drf-performance-doctor/scripts/query_profile.py \
    --settings config.settings --url "/api/books-search/?q=CAT-000010" --explain
```
