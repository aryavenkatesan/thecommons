#!/usr/bin/env bash
# Throwaway local stack for QA (used by Devin; works for anyone on Linux).
#
#   scripts/qa-stack.sh up      reset the QA database, seed it, start every app
#   scripts/qa-stack.sh down    stop the apps
#
# Run scripts/qa-setup.sh once first; it installs everything this needs.
#
# Safe by construction: every setting is exported here, and exported values win
# over .env / .env.local, so real credentials in those files are never used.
# Redis gets its own port, because this wipes it.
# The database is always on localhost. No broadcast, scrape or Celery worker is
# started, so nothing can be submitted to a real community calendar.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="$HOME/.local/bin:$PATH"
RUN="${QA_RUN_DIR:-/tmp/commons-qa}"
DB=commons_qa
PASSWORD=qa-password-123

export DJANGO_ENV=dev DJANGO_SETTINGS_MODULE=backend.settings
export DATABASE_URL="postgresql://$DB:$DB@localhost:5432/$DB"
export REDIS_URL=redis://localhost:6390/0 REDIS_CACHE_URL=redis://localhost:6390/1
export DJANGO_SECRET_KEY=qa-only THE_COMMONS_API_KEY=qa-only CRON_SECRET=qa-only
export BETTER_AUTH_SECRET=qa-only-secret-not-used-anywhere-else
export BETTER_AUTH_URL=http://localhost:3000 NEXT_PUBLIC_BETTER_AUTH_URL=http://localhost:3000
export BETTER_AUTH_JWKS_URL=http://localhost:3000/api/auth/jwks BETTER_AUTH_ISSUER=http://localhost:3000
export NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000 NEXT_PUBLIC_THE_COMMONS_API_KEY=qa-only
export VITE_BROADCAST_API_BASE_URL=http://127.0.0.1:8000 VITE_BETTER_AUTH_URL=http://localhost:3000
export SITE_URL=http://localhost:3000
export MEDIA_ROOT="$RUN/media" BROADCAST_DRY_RUN_DEFAULT=true
# Blank, not unset: an unset key would be filled in from a local .env file.
export BREVO_API_KEY="" GEMINI_API_KEY="" PROD_DATABASE_URL="" BETTER_AUTH_AUDIENCE=""
export BETTER_AUTH_COOKIE_DOMAIN="" VITE_BROADCAST_EXTENSION_ID=""

down() {
  local f
  for f in "$RUN"/*.pid; do
    [ -e "$f" ] || continue
    # Each app runs in its own process group (setsid), so this stops its children too.
    kill -- "-$(cat "$f")" 2>/dev/null || true
    rm -f "$f"
  done
}

start() { # name, directory, command...
  local name=$1 dir=$2
  shift 2
  (cd "$ROOT/$dir" && exec setsid "$@" >"$RUN/$name.log" 2>&1) &
  echo $! >"$RUN/$name.pid"
}

wait_for() { # name, url
  local i
  for i in $(seq 90); do
    curl -fsS -o /dev/null "$2" 2>/dev/null && return 0
    sleep 1
  done
  echo "ERROR: $1 did not start. Last lines of $RUN/$1.log:" >&2
  tail -30 "$RUN/$1.log" >&2
  exit 1
}

reset_db() {
  sudo service postgresql start >/dev/null
  redis-cli -p 6390 ping >/dev/null 2>&1 || redis-server --port 6390 --daemonize yes --save "" --dir "$RUN" >/dev/null
  local i
  for i in $(seq 30); do pg_isready -q -h localhost && break; sleep 1; done
  (cd / && sudo -u postgres psql -q -v ON_ERROR_STOP=1 <<SQL
DROP DATABASE IF EXISTS $DB WITH (FORCE);
DROP ROLE IF EXISTS $DB;
CREATE ROLE $DB LOGIN CREATEDB PASSWORD '$DB';
CREATE DATABASE $DB OWNER $DB;
SQL
  )
  redis-cli -p 6390 -n 0 flushdb >/dev/null
  redis-cli -p 6390 -n 1 flushdb >/dev/null
  cd "$ROOT/backendServer"
  uv run python manage.py migrate --verbosity 0
  # Better Auth owns neon_auth, so Django never migrates it and a blank database
  # has no login tables. Build them from the read-only mirrors, as
  # backend/test_runner.py does. This only ever runs on the local QA database.
  uv run python manage.py shell --verbosity 0 <<'PY'
import os
from django.conf import settings
from django.db import connection
from PIL import Image, ImageDraw
from accounts import models as m

assert connection.settings_dict["HOST"] == "localhost"
with connection.schema_editor() as editor:
    for name in ("User", "Session", "Account", "Verification", "Jwks"):
        editor.create_model(getattr(m, f"BetterAuth{name}"))

# auth.ts leaves id generation to the database (generateId: "uuid"), as on Neon.
with connection.cursor() as cursor:
    for table in ("user", "session", "account", "verification", "jwks"):
        cursor.execute(f'ALTER TABLE neon_auth."{table}" ALTER COLUMN id SET DEFAULT gen_random_uuid()')

# Poster that qa_broadcast_fill attaches to every calendar form.
poster = Image.new("RGB", (1200, 800), "#f5f0e6")
ImageDraw.Draw(poster).text((80, 340), "QA TEST POSTER", fill="#1b1b1b", font_size=100)
poster.save(os.path.join(settings.MEDIA_ROOT, "qa-poster.jpg"))
PY
  uv run python manage.py seed_dev
}

signup() { # email, name, user type
  curl -fsS -o /dev/null http://localhost:3000/api/auth/sign-up/email \
    -H 'content-type: application/json' -H 'origin: http://localhost:3000' \
    -d "{\"email\":\"$1\",\"name\":\"$2\",\"password\":\"$PASSWORD\",\"user_type\":\"$3\"}"
}

case "${1:-}" in
  up)
    mkdir -p "$RUN" "$MEDIA_ROOT"
    down
    reset_db
    start backend backendServer uv run python manage.py runserver 127.0.0.1:8000
    start web theCommonsWeb pnpm dev --port 3000
    start broadcast broadcastWeb pnpm dev --port 5173 --strictPort
    wait_for backend http://127.0.0.1:8000/events/
    wait_for web http://localhost:3000/
    wait_for broadcast http://localhost:5173/
    signup local@example.com "QA Local" LOCAL
    signup business@example.com "QA Business" BUSINESS
    signup venue@example.com "QA Venue" VENUE
    (cd "$ROOT/backendServer" && uv run python manage.py set_broadcast_access business@example.com 2)
    cat <<INFO

QA stack is up. Everything is local and disposable.
  Main site          http://localhost:3000
  Broadcast console  http://localhost:5173
  API                http://127.0.0.1:8000
  Accounts           local@example.com, business@example.com (has broadcast access), venue@example.com
  Password           $PASSWORD
  Logs               $RUN/{backend,web,broadcast}.log
INFO
    ;;
  down) down ;;
  *) echo "usage: $0 up|down" >&2; exit 2 ;;
esac
