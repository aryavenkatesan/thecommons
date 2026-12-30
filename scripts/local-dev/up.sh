#!/usr/bin/env bash
# Start the local stack; Ctrl-C stops everything except the database container.
# Port 3001 is used because 3000 is often taken by another project.
set -euo pipefail
cd "$(dirname "$0")/../.."

if ! grep -Eq '^DATABASE_URL=.*@(127\.0\.0\.1|localhost):5443/' backendServer/.env; then
  echo "backendServer/.env is not pointed at the local database; refusing to start." >&2
  exit 1
fi

for port in 3001 5173 8000; do
  if lsof -nP -iTCP:"$port" -sTCP:LISTEN >/dev/null; then
    echo "Port $port is already in use." >&2
    exit 1
  fi
done

if docker container inspect thecommons-db >/dev/null 2>&1; then
  docker start thecommons-db >/dev/null
else
  docker run -d --name thecommons-db --restart unless-stopped \
    -e POSTGRES_USER=commons -e POSTGRES_PASSWORD=commons -e POSTGRES_DB=thecommons_dev \
    -p 127.0.0.1:5443:5432 -v thecommons-db-data:/var/lib/postgresql/data postgres:17 >/dev/null
fi
until docker exec thecommons-db pg_isready -q -h 127.0.0.1 -U commons -d thecommons_dev; do sleep 1; done
redis-cli ping >/dev/null || { echo "Redis is not running (brew services start redis)." >&2; exit 1; }

mkdir -p .local-dev/logs
pids=()
stop() {
  trap - EXIT INT TERM
  for pid in "${pids[@]}"; do pkill -TERM -P "$pid" 2>/dev/null || true; kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap stop EXIT INT TERM

start() { # start <name> <dir> <command...>
  local name=$1 dir=$2
  shift 2
  (cd "$dir" && exec "$@") >".local-dev/logs/$name.log" 2>&1 &
  pids+=($!)
}

# Set here rather than in .env, where it would leak into the test suite.
export BROADCAST_ENABLE_MOCK=1

# Beat is left out: it would schedule real ingestion and digest runs.
start backend backendServer uv run python manage.py runserver 127.0.0.1:8000
start worker backendServer uv run celery -A backend worker -Q celery,broadcast -c 1 -l info
start web theCommonsWeb pnpm exec next dev --turbopack -p 3001
start broadcast broadcastWeb pnpm exec vite --port 5173 --strictPort

echo "Website   http://localhost:3001"
echo "Broadcast http://localhost:5173"
echo "API       http://127.0.0.1:8000/events/"
echo "Logs      .local-dev/logs/   (Ctrl-C to stop)"
wait
