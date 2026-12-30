# Backend rules

Loaded automatically when you work in this folder. Full map: [AGENTS.md](AGENTS.md).

## Who may import whom

| App | May import from |
|---|---|
| `broadcast` | no other app (only `backend.jwt_auth`) |
| `accounts` | `events`, `newsletter` |
| `newsletter` | `events`, `accounts` |
| `ingestion` | `events`, `accounts` |
| `events` | `accounts`, `newsletter`, and only `StagedEvent` from `ingestion` |

`backend/tests/test_architecture_fast.py` enforces this table. If it fails, change your code, not the table. Duplicated lists such as broadcast's towns are duplicated on purpose.

## Database changes

- Change the model, run `makemigrations`, then `migrate`. Commit the migration with the model.
- Never edit, rename or delete a migration that is on `main`. Production has already run it. Add a new one.
- Never rename a `db_table`, or a column in `events_userprofile`. Next.js writes to that table with raw SQL.
- Prefer adding over changing. Removing or renaming a field takes two pull requests: first stop using it, then remove it after that has deployed.
- Never make Django manage a `neon_auth` model. See [accounts/CLAUDE.md](accounts/CLAUDE.md).

## Endpoints

- Every view declares its own `@authentication_classes` and `@permission_classes`. There is no global default, so a view without them is public.
- URLs are matched exactly, including the trailing slash. Register them in the app's own `urls.py`.
- Users are `accounts.models.BetterAuthUser`, never `django.contrib.auth.User`.

## Background jobs

- Three queues: default, `scrape`, `broadcast`. Anything that opens a browser goes on `scrape` or `broadcast` through `CELERY_TASK_ROUTES`.
- The `broadcast` and `scrape` workers run one job at a time (`-c 1`). Raising that causes duplicate submissions.
- Redis DB 0 is the job queue and DB 1 is the cache.

## Before you finish

```bash
DJANGO_SETTINGS_MODULE=backend.settings.test uv run python manage.py test --tag=fast   # seconds
DJANGO_SETTINGS_MODULE=backend.settings.test uv run python manage.py test --tag=db
uv run python manage.py makemigrations --check --dry-run
```

New test files need `@tag("fast")` or `@tag("db")`, or CI skips them.
