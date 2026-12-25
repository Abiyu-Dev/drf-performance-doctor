# Serializers and performance

Contents: nested serializers, dotted source, relation fields, SerializerMethodField,
depth, different serializers for list and detail, to_representation, what to measure.

A serializer decides which related objects get read. The view's queryset decides whether those
reads cost a query each. Most serializer performance problems are fixed in the queryset
(`queryset-optimization.md`), not in the serializer.

## Nested serializers

```python
class BookSerializer(serializers.ModelSerializer):
    author = AuthorBriefSerializer(read_only=True)
```

Symptom: one `SELECT` on the author table per book.
Cause: `book.author` loads lazily.
Fix: `select_related("author")` in the view queryset.
Verify: query count drops to a small constant, response body identical.

For a nested serializer over a reverse or many-to-many relation (`many=True`), use
`prefetch_related`.

## Dotted source

`CharField(source="author.name")` reads `book.author` for every row. Same fix as above.

## Relation fields

`StringRelatedField`, `SlugRelatedField` and `HyperlinkedRelatedField` read the related object
for each row (or each related row when `many=True`). `PrimaryKeyRelatedField` on a **forward**
foreign key does not need the related object (DRF reads the stored id), but with `many=True`
it queries the relation.

Fix: `prefetch_related` for many-valued relations, `select_related` for forward ones.

Watch the `__str__` of the related model: `StringRelatedField` calls it, and a `__str__` that reads
another relation adds a query per row.

## SerializerMethodField

```python
review_count = serializers.SerializerMethodField()


def get_review_count(self, obj):
    return obj.reviews.count()  # one query per object
```

Fixes, in order of preference:

1. **Annotate in the view** and expose it as a plain field:

   ```python
   queryset = Book.objects.annotate(review_count=Count("reviews")).order_by("id")
   ```

   ```python
   review_count = serializers.IntegerField(read_only=True)
   ```

2. **Prefetch the relation** and compute from memory. `obj.reviews.all()` and `.count()` use the
   prefetch cache, `.filter(...)` does not (`n-plus-one.md`).
3. If the method must stay, make sure it does no database work for rows it does not need.

A method field is not always a problem: methods that only read attributes or format values are
fine. The scanner flags only methods that query.

## Meta.depth

`depth = 1` nests every relation automatically, which means a lookup per relation per row. Replace
it with explicit nested serializers and matching `select_related` or `prefetch_related`, or
list only the fields you need.

## Different serializers for lists and details

A list endpoint usually needs fewer fields than a detail endpoint. Override
`get_serializer_class` so the list uses a lean serializer:

```python
def get_serializer_class(self):
    return BookListSerializer if self.action == "list" else BookDetailSerializer
```

Changing the fields of a public API is a breaking change. Do it only when asked.

## to_representation overrides

Custom `to_representation` methods run once per object. Look there for queries and for expensive
work such as building large dictionaries or calling external services.

## Writes

Serializer validation with `UniqueValidator` or `queryset=` fields runs a query per field per
request. For bulk creation through `many=True`, validation queries repeat per item. If bulk writes
are slow, profile a POST with `--method POST --json-body '...'` (the profiler rolls the request back).

## Measure

After any serializer change, run `query_profile.py` on the endpoint again and compare the response
body. A serializer change that alters the JSON is a behavior change.
