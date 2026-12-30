"""Run with: python3 -m unittest discover scripts/tests"""

import importlib.util
import json
import pathlib
import subprocess
import sys
import unittest
from unittest import mock

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "claude-guard.py"
REPO = SCRIPT.parents[1]

spec = importlib.util.spec_from_file_location("claude_guard", SCRIPT)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def bash(command, branch="feature"):
    with mock.patch.object(guard, "current_branch", return_value=branch):
        result = guard.check_bash(command, str(REPO))
    return result and result[0]


class BashTest(unittest.TestCase):
    def test_denied(self):
        for command in (
            "git push origin main",
            "git push origin HEAD:main",
            "git push -u origin feature:refs/heads/main",
            "cd theCommonsWeb && git push origin main",
            "git add . && git commit -m 'x; y' && git push origin +main",
            "git -C /tmp/x push origin main",
            "git push --all origin",
            "cd theCommonsWeb; npm install",
            "npm i lodash",
        ):
            self.assertEqual(bash(command), "deny", command)

    def test_bare_push_depends_on_the_branch(self):
        for command in ("git push", "git push origin", "git push -u origin HEAD"):
            self.assertEqual(bash(command, branch="main"), "deny", command)
            self.assertIsNone(bash(command), command)

    def test_push_follows_a_branch_change_in_the_same_command(self):
        for command in (
            "git checkout main && git merge feature && git push",
            "git switch main; git push origin HEAD",
        ):
            self.assertEqual(bash(command), "deny", command)
        for command in (
            "git checkout -b feat && git commit -m x && git push -u origin HEAD",
            "git switch -c feat && git push",
        ):
            self.assertIsNone(bash(command, branch="main"), command)
        for command in (
            "git checkout -- a.py && git push",
            "git checkout a.py && git push",
        ):
            self.assertEqual(bash(command, branch="main"), "deny", command)

    def test_wrapped_commands_are_seen(self):
        for command in (
            "bash -c 'git push origin main'",
            "timeout 60 git push origin main",
            "if true; then git push origin main; fi",
            "sudo git push origin main",
        ):
            self.assertEqual(bash(command), "deny", command)
        for command in (
            "export DATABASE_URL=postgres://x; uv run python manage.py migrate",
            "sudo -u postgres psql -c 'DROP TABLE events_event'",
            "git push -fu origin feature",
            "gh -R o/r pr merge 3",
        ):
            self.assertEqual(bash(command), "ask", command)

    def test_asked(self):
        for command in (
            "git push --force origin feature",
            "gh pr merge 12 --squash",
            "gh api -X PUT repos/o/r/pulls/12/merge",
            "docker compose down -v",
            "uv run python manage.py flush --noinput",
            "DATABASE_URL=postgres://x uv run python manage.py migrate",
            "uv run python manage.py migrate accounts zero",
            "psql \"$DATABASE_URL\" -c 'DROP TABLE events_event'",
        ):
            self.assertEqual(bash(command), "ask", command)

    def test_ordinary_work_is_untouched(self):
        for command in (
            "git push -u origin feature",
            "git push --force-with-lease origin feature",
            "git push origin fix/main-page",
            "git commit -m 'never git push origin main; npm install'",
            "cat > notes.md <<'EOF'\ngit push origin main\nnpm install\nEOF\nls",
            "npm i -g pnpm@11",
            "npm run build",
            "pnpm install",
            "docker compose down",
            "uv run python manage.py makemigrations && uv run python manage.py migrate",
            "grep -rn 'DROP TABLE' docs",
            'echo "it\'s fine"',
        ):
            self.assertIsNone(bash(command), command)


class FileTest(unittest.TestCase):
    def check(self, rel):
        result = guard.check_file(str(REPO / rel))
        return result and result[0]

    def test_migrations(self):
        path = "backendServer/accounts/migrations/0001_initial.py"
        with mock.patch.object(guard, "is_published", return_value=True):
            self.assertEqual(self.check(path), "deny")
        with mock.patch.object(guard, "is_published", return_value=False):
            self.assertIsNone(self.check(path))

    def test_core_files_and_secrets_ask(self):
        for rel in (
            "backendServer/.env",
            "theCommonsWeb/.env.local",
            "theCommonsWeb/src/lib/auth.ts",
            "backendServer/backend/settings/prod.py",
            "deploy/nginx/thecommons.conf",
        ):
            self.assertEqual(self.check(rel), "ask", rel)

    def test_protected_paths_exist(self):
        for prefix in guard.ASK_BEFORE_EDITING:
            self.assertTrue(
                (REPO / prefix).exists(), f"{prefix} moved; update the guard"
            )

    def test_everyday_files_are_untouched(self):
        for rel in (
            "backendServer/.env.example",
            "backendServer/accounts/models.py",
            "theCommonsWeb/src/app/globals.css",
            "backendServer/broadcast/adapters/new_site.py",
            "broadcastExtension/manifest.json",
        ):
            self.assertIsNone(self.check(rel), rel)
        self.assertIsNone(guard.check_file("/tmp/elsewhere/.env"))


class HookProtocolTest(unittest.TestCase):
    def run_hook(self, payload):
        return subprocess.run(
            [sys.executable, str(SCRIPT)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
        )

    def test_decision_is_printed_as_hook_json(self):
        done = self.run_hook(
            {
                "tool_name": "Bash",
                "cwd": str(REPO),
                "tool_input": {"command": "npm install"},
            }
        )
        output = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual((done.returncode, output["permissionDecision"]), (0, "deny"))

    def test_silent_when_there_is_nothing_to_say(self):
        done = self.run_hook({"tool_name": "Bash", "tool_input": {"command": "ls"}})
        self.assertEqual((done.returncode, done.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
