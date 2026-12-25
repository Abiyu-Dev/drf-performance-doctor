# Database indexes

Contents: when an index helps, how to confirm a missing one, how to add one, composite indexes,
costs, migration safety.

## Symptom

The query count is fine, the endpoint filters or sorts on a column, and the database plan shows a
full table scan. `query_profile.py --explain` prints the plan:

| Database | Full scan looks like | Index use looks like |
|---|---|---|
| SQLite | `SCAN library_book` | `SEARCH library_book USING INDEX ...` |
| PostgreSQL | `Seq Scan on library_book` | `Index Scan using ...` or `Bitmap Index Scan` |
| MySQL | `type: ALL` | `type: ref` or `range` with a `key` |

Measured on the demo project (2,000 books): filtering `catalog_number` (no index) shows
`SCAN library_book`, while filtering `isbn` (`db_index=True`) shows
`SEARCH library_book USING INDEX`.

Do not conclude from a scan alone. On small tables a scan is often the fastest plan and databases
choose it on purpose. An index matters when the table is large and the filter is selective (it
matches a small fraction of the rows).

## What an index helps

- `WHERE` filters on the column (`filter(isbn=...)`)
- `ORDER BY` on the column, especially with a `LIMIT`
- JOINs and lookups on foreign keys (Django indexes foreign keys automatically)

It does not help `LIKE '%text%'`, functions applied to the column (`Lower(name)` without a matching
expression index), or filters that match most of the table.

## Adding an index in Django

On a field:

```python
catalog_number = models.CharField(max_length=20, db_index=True)
```

On the model, which also allows several columns:

```python
class Meta:
    indexes = [models.Index(fields=["author", "published_year"], name="book_author_year_idx")]
```

Then `python manage.py makemigrations` and `python manage.py migrate`. Re-run the profiler with
`--explain` to see the plan change.

## Composite indexes

Column order matters. An index on `(author, published_year)` serves filters on `author` alone and on
`author` plus `published_year`, but generally not on `published_year` alone. Put the column you
always filter on first. For a filter plus a sort, put the equality column first and the sort
column second.

## Costs

- Every index slows `INSERT`, `UPDATE` and `DELETE` slightly and takes disk space.
- Unused indexes are pure cost. Add indexes for queries you measured, not for every column.
- Unique constraints already create an index. Do not add another on the same column.

## Migration safety

Creating an index on a large table can take a long time and, depending on the database, block writes.

- **PostgreSQL:** a plain `CREATE INDEX` blocks writes to the table while it runs. Django provides
  `AddIndexConcurrently` in `django.contrib.postgres.operations`, which builds the index without that
  lock. It requires a migration with `atomic = False`. Check the Django documentation for your version.
- **MySQL and others:** behavior depends on the engine and version. Read your database's documentation
  on online index creation before running the migration on a large production table.
- Test the migration on a copy of production-sized data first and note how long it took.
- Never run a migration against a production database as part of "trying" a fix.

## Verify

1. `--explain` before: scan. After: index search.
2. Compare timings on a table of realistic size, not on the demo data.
3. Confirm writes did not slow down in a way that matters for the workload.
