# Local Development

Everything runs on your machine with made-up data. Nothing here uses a hosted database, email or LLM key.

| Service | Address |
|---------|---------|
| Website (theCommonsWeb) | http://localhost:3001 |
| Broadcast console (broadcastWeb) | http://localhost:5173 |
| API (backendServer) | http://127.0.0.1:8000 |
| Postgres (`thecommons-db` container) | 127.0.0.1:5443 |
| Redis | localhost:6379, databases 10 (Celery) and 11 (cache) |

## Everyday use

```bash
scripts/local-dev/up.sh      # start everything; Ctrl-C stops it
scripts/local-dev/seed.sh    # in a second terminal: migrate, sample events, test account
```

Both scripts refuse to run unless `backendServer/.env` points at the local database. The test account's sign-in is at the top of `seed.sh`; it has full broadcast access. Logs are in `.local-dev/logs/`.

## First-time setup

1. Install Docker, Redis, `uv` and pnpm 11, then run `uv sync` in `backendServer/` and `pnpm install` in both frontends.
2. Copy each `.env.example` (`theCommonsWeb` uses `.env.local`) and set:
   - `DATABASE_URL=postgresql://commons:commons@127.0.0.1:5443/thecommons_dev` in the backend and website files.
   - Every Better Auth URL to port 3001: `BETTER_AUTH_JWKS_URL`, `BETTER_AUTH_ISSUER`, `BETTER_AUTH_URL`, `NEXT_PUBLIC_BETTER_AUTH_URL`, `VITE_BETTER_AUTH_URL`.
   - `http://localhost:3001` in `CORS_EXTRA_ORIGINS`, `CSRF_TRUSTED_ORIGINS` and `BETTER_AUTH_TRUSTED_ORIGINS`.
   - `REDIS_URL=redis://localhost:6379/10` and `REDIS_CACHE_URL=redis://localhost:6379/11`.
   - `BROADCAST_DRY_RUN_DEFAULT=true`, with `BREVO_API_KEY` and `GEMINI_API_KEY` left empty.
3. Run `up.sh`, then `seed.sh`.

## Broadcast extension

Open `chrome://extensions`, turn on Developer mode, choose **Load unpacked** and select `broadcastExtension/`. Put the ID it shows in `VITE_BROADCAST_EXTENSION_ID` in `broadcastWeb/.env`. The extension only accepts messages from port 5173, so keep the console there.

The extension and server-side adapters open the real calendar sites. Use the `Mock Community Calendar (local)` site for test submissions.

## Limits

- AI autofill and event ingestion need a `GEMINI_API_KEY`.
- Emails are not sent without a `BREVO_API_KEY`.
- Celery beat is not started, so scheduled ingestion and digests don't run.
