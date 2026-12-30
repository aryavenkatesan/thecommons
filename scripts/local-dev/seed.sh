#!/usr/bin/env bash
# Prepare the local database: tables, sample events and a made-up account.
# The website must be running for the account step (scripts/local-dev/up.sh).
set -euo pipefail
cd "$(dirname "$0")/../.."

WEB=http://localhost:3001
EMAIL=dev@example.test
PASSWORD=local-dev-only-password

if ! grep -Eq '^DATABASE_URL=.*@(127\.0\.0\.1|localhost):5443/' backendServer/.env; then
  echo "backendServer/.env is not pointed at the local database; refusing to seed." >&2
  exit 1
fi

(cd backendServer && uv run python manage.py migrate --noinput)
docker exec -i thecommons-db psql -q -v ON_ERROR_STOP=1 -U commons -d thecommons_dev \
  < scripts/local-dev/neon_auth.sql
(cd backendServer && uv run python manage.py seed_dev)

if curl -fsS -o /dev/null "$WEB/api/auth/ok" 2>/dev/null; then
  curl -sS -o /dev/null -w 'sign-up: %{http_code} (422 means it already exists)\n' \
    -X POST "$WEB/api/auth/sign-up/email" \
    -H "Origin: $WEB" -H 'Content-Type: application/json' \
    -d "{\"name\":\"Dev Tester\",\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}"
  (cd backendServer && uv run python manage.py set_broadcast_access "$EMAIL" 2)
else
  echo "Website not running: skipped the test account. Run this again after up.sh."
fi
