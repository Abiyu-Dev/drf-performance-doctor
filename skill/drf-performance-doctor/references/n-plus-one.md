# N+1 queries

Contents: symptom, why it happens, common causes, fixes, how to verify, traps.

## Symptom

`query_profile.py` reports "Probable N+1: YES" and one query shape repeats about once per row,
for example:

```
  50x  SELECT ... FROM "library_author" WHERE "library_author"."id" = ? LIMIT ?
```

The total query count grows with page size (1 query for the list, plus 1 per row for each
related object that is read).

## Why it happens

Django loads related objects lazily. The first time code reads `book.author`, Django runs a
query for that author. Serializing a page of 50 books that each read `book.author` and
`book.publisher` costs 1 + 50 + 50 queries.

## Common causes in DRF

| Cause | Example |
|---|---|
| Nested serializer on a foreign key | `author = AuthorSerializer(read_only=True)` |
| Dotted source | `CharField(source="author.name")` |
| Reverse or many-to-many relation fields | `StringRelatedField(many=True)`, `SlugRelatedField(many=True, ...)` |
| `Meta.depth = 1` or more | automatic nesting |
| `SerializerMethodField` that queries | `return obj.reviews.count()` |
| `__str__` or a property that reads a relation | `def __str__(self): return f"{self.author.name}: {self.title}"` used by `StringRelatedField` |
| Permission or filter code that reads relations per object | custom `has_object_permission` on list actions, or per-row checks in `to_representation` |

## Fixes

Pick by relation type:

**Foreign key or one-to-one (forward): `select_related`**. One JOIN, one query.

```python
queryset = Book.objects.select_related("author", "publisher")
```

**Reverse foreign key or many-to-many: `prefetch_related`**. One extra query for the whole
page, joined in Python.

```python
queryset = Author.objects.prefetch_related("books")
```

**A value computed from related rows (count, sum, exists): `annotate`**.

```python
queryset = Book.objects.annotate(review_count=Count("reviews")).order_by("id")
```

and read it with `serializers.IntegerField(read_only=True)` instead of a method field.
Always add an explicit `order_by` when you paginate an annotated queryset. See
`queryset-optimization.md` for why.

**A filtered or customized prefetch: `Prefetch`**.

```python
from django.db.models import Prefetch

queryset = Author.objects.prefetch_related(
    Prefetch("books", queryset=Book.objects.filter(published_year__gte=2000))
)
```

If you restrict columns inside a prefetch with `.only(...)`, include the foreign key that
links back (for example `author_id`). Otherwise Django loads it lazily per row and the
N+1 comes back. Measured on the demo project for a page of 20 authors:
`Book.objects.only("title")` inside the prefetch ran 178 queries, while
`only("title", "author_id")` ran 2.

For serializers that must work with and without prefetching, make the view responsible for
the queryset. A serializer cannot add `select_related` by itself.

## Verify

Profile the same URL again. For a page of 50 rows you should see a small constant number of
queries (a count query for pagination, the main query, and one per prefetched relation), and
"Probable N+1: no". Then confirm the response body is unchanged.

## Traps

- **Prefetch then filter:** calling `.filter()` or `.order_by()` on a prefetched relation inside
  a serializer method runs a new query and ignores the prefetch cache. Filter inside the
  `Prefetch(...)` queryset instead.
- **What reads the prefetch cache:** on a prefetched relation, `.all()`, `.count()` and
  `.exists()` run no extra query. `.filter(...)`, `.order_by(...)` and other methods that
  build a new queryset do run one query per object.
  (Measured on the demo project: 20 prefetched authors, 0 queries for `.count()`, `.exists()`
  and `.all()`, 20 queries for `.filter(...).count()`.)
- **Detail views:** an N+1 inside a detail endpoint is usually about nested lists. The same
  fixes apply, but a single object means fewer repeated queries, so measure before bothering.
- **Wide joins:** `select_related` across many relations returns wider rows. Select only the
  relations the serializer reads.
- **Exact repeats are not always N+1:** the same author appearing in 10 of the 50 rows produces
  exact repeated statements. After `select_related` they disappear, but a cache for lookups is
  not the right fix.
