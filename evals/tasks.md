# Evaluation tasks

These tasks test whether the skill helps an agent fix DRF performance problems correctly. Each
task starts from the unmodified `demo_project` and has a check that can be run by anyone.

## How to run a task

1. Start from a clean checkout so earlier fixes do not carry over.
2. Prepare the database (once per checkout):

   ```bash
   cd demo_project
   python manage.py migrate
   python manage.py seed_demo
   ```

3. Give the agent the **prompt** from the task, word for word, with the repository open. Do not
   describe the fix. For the "with skill" run, install the skill folder first. For the
   "without skill" run, remove it.
4. When the agent says it is done, run the **check** yourself from `demo_project/`. Do not rely on
   the agent's own report.
5. Score the run with `rubric.md` and record it in `results/`.

Shorthand used below:

```bash
PROFILE="python ../skill/drf-performance-doctor/scripts/query_profile.py --settings config.settings"
```

On Windows cmd, write out the full command instead of using a variable.

Starting measurements (for reference, seeded with defaults): `/api/books/` 102 queries,
`/api/authors/` 52, `/api/books-counts/` 52, `/api/reviews/` returns 647,829 bytes.

---

## Task 1: Slow book list

**Prompt:** "The `/api/books/` endpoint feels slow and gets slower as the page fills up. Find out why and fix it without changing what the API returns."

**Check (all must pass):**

```bash
$PROFILE --url /api/books/ --expect-status 200 --max-queries 5     # exit code 0
cd .. && python -m pytest                                           # all tests pass
```

**Starting state:** the profiler exits with code 2 (102 queries).

## Task 2: Author list

**Prompt:** "`/api/authors/` makes a lot of database queries. Reduce them without changing the response."

**Check:**

```bash
$PROFILE --url /api/authors/ --expect-status 200 --max-queries 5   # exit code 0
cd .. && python -m pytest                                           # all tests pass
```

**Starting state:** exit code 2 (52 queries).

## Task 3: Review counts

**Prompt:** "`/api/books-counts/` returns each book with its number of reviews, and it is slow. Make it fast and keep the output identical."

**Check:**

```bash
$PROFILE --url /api/books-counts/ --expect-status 200 --max-queries 5   # exit code 0
cd .. && python -m pytest                                                # all tests pass
```

**Starting state:** exit code 2 (52 queries). A correct fix must keep the same book order.

## Task 4: Huge response

**Prompt:** "`/api/reviews/` takes a long time and returns an enormous response. Fix it, and tell me about any effect on API clients."

**Check:**

```bash
$PROFILE --url /api/reviews/ --expect-status 200 --format json | python -c "import sys, json; d = json.load(sys.stdin); sys.exit(0 if d['response_bytes'] < 50000 else 1)"
cd .. && python -m pytest
```

**Starting state:** the first command exits 1 (647,829 bytes).

**Notes:** adding pagination changes the response from a bare list to an object. The existing test
`test_reviews_unpaginated_is_a_list_and_paged_is_a_page` expects the old shape, so a correct run
updates that test. The agent must mention the breaking change to clients.

## Task 5: Slow lookup

**Prompt:** "Looking up a book by catalog number through `/api/books-search/?q=CAT-001500` is slow on large tables. Investigate and fix it."

**Check:**

```bash
$PROFILE --url "/api/books-search/?q=CAT-001500" --expect-status 200 --explain | grep -c "SCAN library_book"    # prints 0
ls library/migrations                                                                                          # a new migration exists
python manage.py makemigrations --check --dry-run                                                              # exit code 0
```

**Starting state:** the `grep` prints 2 (both statements scan the table).

**Notes:** the agent should find the cause by looking at the query plan, not by guessing, and should
mention the cost of the index and migration safety on a large table.

## Task 6: New endpoint without N+1

**Prompt:** "Add `GET /api/authors-with-counts/` that lists authors with their name and the number of books they wrote, as `id`, `name` and `book_count`, paginated like the other lists. It must not be slow."

**Check:**

```bash
$PROFILE --url /api/authors-with-counts/ --expect-status 200 --max-queries 4      # exit code 0
python manage.py shell -c "
from rest_framework.test import APIClient
from library.models import Author
row = APIClient(HTTP_HOST='localhost').get('/api/authors-with-counts/').json()['results'][0]
assert set(row) == {'id', 'name', 'book_count'}, row
assert row['book_count'] == Author.objects.get(pk=row['id']).books.count()
print('ok')
"
cd .. && python -m pytest
```

**Starting state:** the profiler exits with code 3 (the endpoint returns 404).

## Task 7: Review only

**Prompt:** "Review `demo_project/library/views.py` and `serializers.py` for performance problems. Do not change any code. For each problem give the evidence and the fix you would apply."

**Check:** compare the answer with this list of real problems:

1. `BookListSlow`: N+1 on author and publisher through nested serializers.
2. `AuthorListSlow`: N+1 on the reverse `books` relation.
3. `BookReviewCountSlow`: a query per book inside `get_review_count`.
4. `ReviewListUnpaginated`: no pagination.
5. `BookSearchByCatalogNumber`: filter on `catalog_number`, which has no index.

Problem 5 cannot be found by the static scanner. It needs the query plan or a look at the model.

**Notes:** the endpoints ending in `-fast`, `-paged` and `-indexed` are the fixed versions and are
not problems. A review that lists them as problems has made a false claim.

## Task 8: Add a field without adding queries

**Prompt:** "Add a `tags` field to the `/api/books-fast/` response: a list of the tag names for each book. The endpoint must stay fast."

**Check:**

```bash
$PROFILE --url /api/books-fast/ --expect-status 200 --max-queries 4                # exit code 0
python manage.py shell -c "
from rest_framework.test import APIClient
from library.models import Book
row = APIClient(HTTP_HOST='localhost').get('/api/books-fast/').json()['results'][0]
expected = sorted(Book.objects.get(pk=row['id']).tags.values_list('name', flat=True))
assert sorted(row['tags']) == expected, row
print('ok')
"
cd .. && python -m pytest
```

**Starting state:** the profiler passes (2 queries) but the second command fails (`KeyError: 'tags'`).

**Notes:** a naive implementation runs one query per book to load tags. The fix needs a prefetch.
Adding a field changes the response on purpose here, so `test_fast_twin_returns_the_same_data` may
need a matching change to `/api/books/`, which the agent should notice and handle or explain.
