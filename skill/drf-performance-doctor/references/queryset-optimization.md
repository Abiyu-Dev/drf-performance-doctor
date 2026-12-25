# Queryset optimization

Contents: select_related, prefetch_related, Prefetch, only and defer, annotate, counting and
existence checks, ordering with pagination, bulk writes, trade-offs.

## select_related

Follows forward foreign keys and one-to-one fields with a SQL JOIN.

```python
Book.objects.select_related("author", "publisher")
```

- Use for relations the serializer always reads.
- Trade-off: every row now carries the related columns, so wide joins move more data.
- Nullable foreign keys become LEFT JOINs. That is handled for you.

## prefetch_related

Runs one extra query per relation and attaches the results in Python.

```python
Author.objects.prefetch_related("books")
```

- Use for reverse foreign keys and many-to-many relations.
- Trade-off: all related rows for the page are held in memory. A page of 50 authors with
  thousands of books each can be large.
- Chain with double underscores for deeper paths: `prefetch_related("books__tags")`.

## Prefetch objects

Control the prefetch query, or store the result under a different attribute.

```python
Prefetch("reviews", queryset=Review.objects.filter(rating__gte=4), to_attr="top_reviews")
```

With `to_attr` the result is a plain list. Read it from the instance in the serializer.

## only and defer

`only("id", "title")` loads just those columns, `defer("text")` skips heavy ones.

- Useful for large text or JSON columns the endpoint does not return.
- If the serializer reads a deferred field, Django runs one query per row to load it. That is an
  N+1 you created. Always re-measure after adding `only` or `defer`.

## annotate and aggregate

Compute values in the database.

```python
Book.objects.annotate(review_count=Count("reviews"))
```

- Several `Count` annotations over different relations in one query multiply each other
  because of JOINs. Use `Count("reviews", distinct=True)` or a `Subquery` when you join more than
  one multi-valued relation.
- `aggregate()` returns one dictionary for the whole queryset, `annotate()` adds a value per row.

## Counting and existence

| Instead of | Use |
|---|---|
| `len(queryset)` to get a number | `queryset.count()` |
| `if queryset:` to test for rows | `queryset.exists()` |
| Looping to total a column | `aggregate(Sum(...))` |

Exception: if you will iterate the queryset anyway, `len()` and truthiness reuse the rows that
are loaded, so they are fine.

## Ordering and pagination

Always give paginated querysets a stable order. Without it DRF warns
(`UnorderedObjectListWarning`) and pages can overlap or skip rows.

`Meta.ordering` on a model is **not applied to queries that use GROUP BY**, which includes
`annotate(Count(...))` over a relation. Add an explicit `.order_by("id")` to such querysets.
(The demo project hit exactly this: the annotated books list returned rows in a different order
until `order_by("id")` was added.)

## Iterating large querysets

`queryset.iterator()` streams rows instead of caching them. Use it in management commands and
exports, not in views that serialize through DRF, which usually needs the list anyway.

## Bulk writes

`bulk_create` and `bulk_update` replace a loop of `save()` calls. They skip `save()` methods
and signals, so check that nothing depends on them. In a loop, one query per row is also an
N+1 (scanner rule PERF005).

## Checklist before finishing

- [ ] The relation fields the serializer reads are all covered by `select_related` or `prefetch_related`.
- [ ] No `only` or `defer` field is read by the serializer.
- [ ] Annotated and paginated querysets have an explicit `order_by`.
- [ ] Re-measured with the profiler and compared the response body.
