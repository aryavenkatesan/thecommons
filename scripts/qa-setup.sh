#!/usr/bin/env bash
# Install everything scripts/qa-stack.sh needs on a blank Ubuntu machine.
# Safe to re-run. Used by .devin/blueprint.yaml and by the paste-in prompts in
# docs/devin-qa.md.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

sudo apt-get update -qq
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq postgresql redis-server curl >/dev/null

if ! node -e 'const [a, b] = process.versions.node.split("."); process.exit(a > 22 || (a == 22 && b >= 13) ? 0 : 1)' 2>/dev/null; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - >/dev/null
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq nodejs >/dev/null
fi
command -v pnpm >/dev/null || sudo "$(command -v npm)" install -g pnpm@11.1.1
export PATH="$HOME/.local/bin:$PATH"
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh

(cd backendServer && uv sync --frozen)
(cd theCommonsWeb && pnpm install --frozen-lockfile)
(cd broadcastWeb && pnpm install --frozen-lockfile)
if [ -z "${PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD:-}" ]; then
  (cd backendServer && uv run playwright install --with-deps chromium)
fi
