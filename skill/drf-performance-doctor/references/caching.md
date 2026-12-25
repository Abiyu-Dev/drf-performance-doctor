# Caching

Contents: when to cache, per-view caching, low-level caching, invalidation, risks.

Cache last. A cache in front of an N+1 endpoint hides the problem until the cache is cold, and the
first request after every expiry is still slow. Fix queries (`n-plus-one.md`), pagination and
indexes first, then decide whether caching is still needed.

## When caching helps

- The same expensive response is requested many times between changes (reference data, public
  lists, dashboards).
- The data can be stale for a known period.
- Queries are already minimal and the remaining cost is unavoidable computation.

## Per-view caching

Django's `cache_page` caches a whole response by URL.

```python
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from django.views.decorators.vary import vary_on_headers


@method_decorator(cache_page(60), name="list")
@method_decorator(vary_on_headers("Authorization"), name="list")
class PublicCatalogViewSet(viewsets.ReadOnlyModelViewSet): ...
```

- The cache key includes the URL and the headers named by `Vary`. If a response depends on who is
  logged in, vary on the credentials header or do not cache it. Caching a per-user response without
  varying can show one user's data to another.
- Use it for public, read-only endpoints.

## Low-level caching

```python
from django.core.cache import cache

key = f"book-stats:{book_id}"
stats = cache.get(key)
if stats is None:
    stats = compute_stats(book_id)
    cache.set(key, stats, timeout=300)
```

- Build keys from everything the value depends on (ids, filters, language).
- Choose a timeout based on how stale the data may be.

## Invalidation

Stale data is the main risk. Options:

- Short timeouts (simple, bounded staleness).
- Delete or update keys when the underlying data changes (signals or in the code that writes). This
  is easy to get wrong when data can change in several places, such as admin, management commands
  and bulk updates, which skip signals.

If you cannot say what invalidates a cache entry, do not add it.

## Other risks

- A popular key expiring can send many requests to the database at once. Stagger timeouts or
  refresh in the background if this matters.
- The default local-memory cache is per process. Production needs a shared backend (Redis or
  Memcached) configured in `CACHES`.
- Do not cache error responses or personalized content by accident.

## Measure

Measure a cold request (first call after clearing the cache) and a warm one. Report both. The
profiler runs in-process and is useful for the cold case. A warm hit that runs 0 queries is the
expected result of a working cache.
