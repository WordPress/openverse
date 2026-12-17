# Redis

The API uses Redis for short-lived caches, rate limiting and long-lived
counters. Locally, Redis runs in the `cache` service of the API's Docker Compose
setup (`api/compose.yml`). In production it is AWS ElastiCache (Redis OSS). The
API is written to keep working when Redis is unavailable: the connection error
is logged as a warning, and the API does the work without the cache.

## Databases

The databases are configured in `api/conf/settings/caches.py`. The API uses two
of them, and no other database numbers.

| Django cache name | Redis database | Default expiry | Used for                                         |
| ----------------- | -------------- | -------------- | ------------------------------------------------ |
| `default`         | 0              | 5 minutes      | Caches, rate limiting and dead link data         |
| `tallies`         | 3              | none           | Counters kept for analysis, and thumbnail errors |

The default expiry only applies to values written with Django's cache API
without a `timeout`. Most code sets its own expiry, as listed below.

## How the API uses Redis

There are two ways the code talks to Redis, and they store keys differently:

- **Django's cache API** (`caches[...]`, or `cache` from `django.core.cache`).
  Keys are stored with a version prefix, so `filtered_sources` is stored as
  `:1:filtered_sources`. Values are pickled, so `redis-cli` shows them as
  binary.
- **The raw Redis client** (`django_redis.get_redis_connection(name)`). Keys and
  values are stored exactly as written.

### `default` (database 0)

| Key                                | Written by                                            | Client       | Expiry                                                           |
| ---------------------------------- | ----------------------------------------------------- | ------------ | ---------------------------------------------------------------- |
| `:1:filtered_sources`              | `search_controller.get_excluded_sources_query()`      | Django cache | 30 seconds (`FILTER_CACHE_TIMEOUT`)                              |
| `:1:sources-<index>`               | `search_controller.get_sources()`                     | Django cache | 4 hours (`SOURCE_CACHE_TIMEOUT`)                                 |
| `:1:sources-<index>-last-complete` | `search_controller.get_sources()`                     | Django cache | none                                                             |
| `:1:throttle_<scope>_<ident>`      | Rate limit classes in `api/utils/throttle.py`         | Django cache | set by Django REST framework for each rate                       |
| `valid:<url>`                      | `check_dead_links()` in `api/utils/check_dead_links/` | raw client   | depends on the status (`LINK_VALIDATION_CACHE_EXPIRY__<status>`) |
| `<query hash>:dead_link_mask`      | `api/utils/dead_link_mask.py`                         | raw client   | 3 hours (`DEAD_LINK_MASK_TTL`)                                   |
| `media:<identifier>:thumb_type`    | `get_image_extension()` in `api/utils/image_proxy/`   | raw client   | 30 days, or 1 day for an unknown type                            |

### `tallies` (database 3)

| Key                                                               | Written by               | Expiry                                   |
| ----------------------------------------------------------------- | ------------------------ | ---------------------------------------- |
| `provider_occurrences:<index>:<week>:<provider>`                  | `api/utils/tallies.py`   | none                                     |
| `provider_appeared_in_searches:<index>:<week>:<provider>`         | `api/utils/tallies.py`   | none                                     |
| `thumbnail_response_code:<month>:<status>`                        | `api/utils/image_proxy/` | none                                     |
| `thumbnail_response_code_by_domain:<domain>:<month>:<status>`     | `api/utils/image_proxy/` | none                                     |
| `thumbnail_response_code_by_provider:<provider>:<month>:<status>` | `api/utils/image_proxy/` | none                                     |
| `thumbnail_http_error:<domain>:<month>:<status>`                  | `api/utils/image_proxy/` | none                                     |
| `thmbfail:<identifier without hyphens>`                           | `api/utils/image_proxy/` | `THUMBNAIL_FAILURE_CACHE_WINDOW_SECONDS` |

`<week>` is the date of that week's Monday (`2026-12-07`) and `<month>` is the
year and month (`2026-12`). In the throttle keys in `default`, `<ident>` is the
client's IP address, or the application's client ID for the rate limits that
apply to API keys. The `thmbfail` keys count repeated thumbnail failures for one
image, so the API can stop requesting a thumbnail that keeps failing.

When you add a new use of Redis, add its keys to these tables.

## Connecting with `redis-cli`

Start the API services first, with `ov just api/up`.

To open `redis-cli` in the `cache` container, connected to database 0:

```shell
ov just docker/cache/cli
```

Arguments are passed on to `redis-cli`, so use `-n` to pick the database. For
example, to open database 3 (`tallies`):

```shell
ov just docker/cache/cli -n 3
```

Or run a single command:

```shell
ov just docker/cache/cli -n 3 KEYS 'thumbnail_response_code:*'
```

The `cache` service is also published on port 50263, so a `redis-cli` installed
on your computer can connect with `redis-cli -p 50263 -n 3`.

To delete everything in every database, which is handy when a stale cached value
gets in the way locally:

```shell
ov just docker/cache/flushall
```

```{caution}
Avoid `KEYS` on a large database, such as the one in production: it blocks
Redis while it runs. Use `SCAN` there instead.
```

## Connecting from IPython

`ov just api/ipython` opens a Django shell in the `web` container, with the
API's settings loaded. From there, use the same clients as the code.

With the raw client, to read keys exactly as they are stored:

```python
import django_redis

tallies = django_redis.get_redis_connection("tallies")
tallies.get("thumbnail_response_code:2026-12:200")

default = django_redis.get_redis_connection("default")
default.get("media:<identifier>:thumb_type")
```

With Django's cache API, which adds the version prefix and unpickles values for
you:

```python
from django.core.cache import caches

default_cache = caches["default"]
default_cache.get("filtered_sources")
default_cache.get("sources-image")
```
