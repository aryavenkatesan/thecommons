"""The boundaries the system depends on, in one place.

If a change trips one of these, assume the change is wrong, not the test. The
reasons are in backendServer/CLAUDE.md and docs/broadcast.md.
"""

import ast
import json
import pathlib

from django.conf import settings
from django.test import SimpleTestCase, tag

BACKEND = pathlib.Path(__file__).resolve().parents[2]
REPO = BACKEND.parent
APPS = {"accounts", "events", "newsletter", "ingestion", "broadcast", "devtools"}

# app -> the other apps it may import from.
ALLOWED_IMPORTS: dict[str, set[str]] = {
    "broadcast": set(),
    "accounts": {"events", "newsletter"},
    "newsletter": {"events", "accounts"},
    "ingestion": {"events", "accounts"},
    # events owns the user-submission endpoints, which write StagedEvent rows.
    "events": {"accounts", "newsletter", "ingestion"},
}

DJANGO_USER = {"django.contrib.auth.models.User", "django.contrib.auth.get_user_model"}


def _imports(path: pathlib.Path) -> set[str]:
    """Absolute `module` / `module.name` strings imported anywhere in a file."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def _app_files(app: str):
    for path in (BACKEND / app).rglob("*.py"):
        if not {"tests", "migrations"} & set(path.relative_to(BACKEND).parts):
            yield path


def _worker_command(service: str) -> list[str]:
    """The `command: [...]` of one docker-compose.yml service."""
    in_service = False
    for line in (REPO / "docker-compose.yml").read_text().splitlines():
        if line.startswith("  ") and line[2:3].strip() and line.endswith(":"):
            in_service = line.strip() == f"{service}:"
        elif in_service and line.strip().startswith("command: ["):
            return json.loads(line.partition("command:")[2])
    raise AssertionError(f"no command found for {service} in docker-compose.yml")


@tag("fast")
class AppBoundaryTest(SimpleTestCase):
    def test_apps_only_import_their_allowed_neighbours(self):
        for app, allowed in ALLOWED_IMPORTS.items():
            for path in _app_files(app):
                used = {m.split(".")[0] for m in _imports(path)} & APPS
                self.assertLessEqual(
                    used - {app}, allowed, f"{path.relative_to(REPO)} crosses an app boundary"
                )

    def test_events_only_takes_staged_event_from_ingestion(self):
        for path in _app_files("events"):
            used = {m for m in _imports(path) if m.split(".")[0] == "ingestion"}
            self.assertLessEqual(
                used, {"ingestion.models.StagedEvent"}, str(path.relative_to(REPO))
            )

    def test_app_users_are_never_django_users(self):
        for app in APPS:
            for path in _app_files(app):
                self.assertFalse(
                    _imports(path) & DJANGO_USER,
                    f"{path.relative_to(REPO)}: use accounts.models.BetterAuthUser",
                )


@tag("fast")
class WorkerTopologyTest(SimpleTestCase):
    def test_browser_queues_have_exactly_one_worker_slot(self):
        # Orphan recovery treats every `running` submission as abandoned, which
        # is only true while a single worker process drains the queue.
        for service, queue in (("broadcast-worker", "broadcast"), ("scrape-worker", "scrape")):
            command = _worker_command(service)
            self.assertEqual(command[command.index("-Q") + 1], queue)
            self.assertEqual(command[command.index("-c") + 1], "1", f"{service} must stay at 1")

    def test_browser_tasks_stay_off_the_default_queue(self):
        queues = {task: route["queue"] for task, route in settings.CELERY_TASK_ROUTES.items()}
        self.assertLessEqual(
            {
                "ingestion.tasks.scrape_all_sources_task": "scrape",
                "broadcast.tasks.process_broadcast_queue": "broadcast",
                "broadcast.tasks.recover_broadcast_orphans": "broadcast",
            }.items(),
            queues.items(),
        )
