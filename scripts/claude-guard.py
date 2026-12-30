#!/usr/bin/env python3
"""PreToolUse hook: stops Claude before the few actions that are hard to undo.

A safety net against slips, not a sandbox: it reads the command, it doesn't run it.

Two answers. `deny` is for things with a better way that is always available.
`ask` shows the person a yes/no prompt with the reason in plain language.
Wired up in .claude/settings.json; tested by scripts/tests/test_claude_guard.py.
"""

import json
import pathlib
import re
import shlex
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parent.parent

# Path prefixes (relative to the repo) that hold up everything else.
ASK_BEFORE_EDITING = {
    "theCommonsWeb/src/lib/auth.ts": "This is the sign-in system. A mistake here can lock everyone out.",
    "theCommonsWeb/src/lib/auth-schema.ts": "This describes the sign-in database tables, which Better Auth owns.",
    "theCommonsWeb/src/lib/redirect-allowlist.ts": "This decides where people may be sent after signing in.",
    "backendServer/backend/jwt_auth.py": "This checks that a signed-in person is who they say they are.",
    "backendServer/backend/permissions.py": "This decides who is allowed to use each part of the API.",
    "backendServer/backend/settings/": "These settings control the live site as well as local development.",
    "backendServer/backend/celery.py": "This runs every background job.",
    "docker-compose.yml": "This defines every service on the live server.",
    "Dockerfile.frontend": "This builds the live websites.",
    "backendServer/Dockerfile": "This builds the live backend.",
    "deploy/": "This is live server configuration.",
    ".github/workflows/": "This runs the checks and the automatic deploy.",
    ".claude/settings.json": "This turns the safety checks on and off.",
    "scripts/claude-guard.py": "This is the safety check itself.",
}

# Words that run, or introduce, the command after them.
PREFIXES = {
    "env",
    "exec",
    "time",
    "timeout",
    "nohup",
    "if",
    "then",
    "else",
    "do",
    "!",
    "{",
}

DESTRUCTIVE_SQL = re.compile(
    r"\b(drop\s+(table|schema|database)|truncate\s|delete\s+from\s)", re.I
)


def is_published(path: str) -> bool:
    """True when the file is already on main, so other databases may have run it."""
    for ref in ("origin/main", "main"):
        result = subprocess.run(
            ["git", "cat-file", "-e", f"{ref}:{path}"], cwd=REPO, capture_output=True
        )
        if result.returncode == 0:
            return True
    return False


def current_branch(cwd: str) -> str:
    result = subprocess.run(
        ["git", "symbolic-ref", "--short", "HEAD"],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def check_file(file_path: str):
    try:
        rel = pathlib.Path(file_path).resolve().relative_to(REPO).as_posix()
    except ValueError:
        return None
    name = rel.rsplit("/", 1)[-1]

    if re.search(r"/migrations/\d{4}_\w+\.py$", rel) and is_published(rel):
        return "deny", (
            f"{rel} is already on main, so the live database has probably run it and will not "
            "run it again. Leave it alone and create a new migration with makemigrations."
        )
    if name.startswith(".env") and not name.endswith(".example"):
        return (
            "ask",
            f"{rel} holds passwords and keys, and decides which database is used.",
        )
    for prefix, reason in ASK_BEFORE_EDITING.items():
        if rel == prefix or (prefix.endswith("/") and rel.startswith(prefix)):
            return "ask", f"{reason} ({rel})"
    return None


def split_commands(command: str) -> list[list[str]]:
    """Break a shell line into simple commands, honouring quotes and dropping heredoc bodies."""
    command = re.sub(
        r"<<-?\s*(['\"]?)(\w+)\1(.*?)\n.*?\n\s*\2(?=\n|$)", r"\3", command, flags=re.S
    )
    command = command.replace("\\\n", " ")
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    commands: list[list[str]] = [[]]
    for token in lexer:
        if token and set(token) <= set(";&|()\n"):
            commands.append([])
        else:
            commands[-1].append(token)
    return [c for c in commands if c]


def branch_after(args: list[str], cwd: str) -> str | None:
    """The branch `git checkout`/`git switch` moves to; None if it isn't moving."""
    if args[:1] not in (["checkout"], ["switch"]) or "--" in args:
        return None
    names = [a for a in args[1:] if a == "-" or not a.startswith("-")]
    if not names:
        return None
    if {"-b", "-B", "-c", "-C"} & set(args) or names[0] == "main":
        return names[0]
    # Otherwise the word may be a file to restore, so ask git.
    ref = "@{-1}" if names[0] == "-" else f"refs/heads/{names[0]}"
    result = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", "--abbrev-ref", ref],
        cwd=cwd,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() or None


def check_git(args: list[str], cwd: str, state: dict):
    while args and args[0].startswith("-"):
        if args[0] == "-C" and len(args) > 1:
            cwd = str(pathlib.Path(cwd, args[1]))
        args = args[2:] if args[0] in ("-C", "-c") else args[1:]
    state["branch"] = branch_after(args, cwd) or state.get("branch")
    if not args or args[0] != "push":
        return None

    positional = [a for a in args[1:] if not a.startswith("-")]
    refs = positional[1:]
    targets = {
        r.lstrip("+").rpartition(":")[2].removeprefix("refs/heads/") for r in refs
    }
    if not refs or "HEAD" in targets:
        targets.add(state["branch"] or current_branch(cwd))
    if "main" in targets or {"--all", "--mirror"} & set(args):
        return "deny", (
            "Pushing to main puts the change on the live site straight away. "
            "Push a branch and open a pull request instead."
        )
    short_flags = "".join(a for a in args[1:] if re.fullmatch(r"-[a-zA-Z]+", a))
    if "--force" in args or "f" in short_flags or any(r.startswith("+") for r in refs):
        return "ask", "A forced push can erase someone else's work on that branch."
    return None


def check_simple_command(words: list[str], cwd: str, state: dict):
    """`state` carries the branch and exported variables along one command line."""
    env = list(state.setdefault("exported", []))
    while words and (re.match(r"^\w+=", words[0]) or words[0] in PREFIXES):
        env.append(words[0])
        words = words[1:]
        if env[-1] == "timeout":
            while words and re.match(r"^(-|\d)", words[0]):
                words = words[1:]
    if words[:2] and words[0] == "sudo":
        words = words[3:] if words[1] == "-u" else words[1:]
    if not words:
        return None
    program, args = words[0].rsplit("/", 1)[-1], words[1:]

    if program == "export":
        state["exported"] += args
        return None
    if program in ("bash", "sh", "zsh") and "-c" in args[:-1]:
        return check_bash(args[args.index("-c") + 1], cwd)
    if program == "git":
        return check_git(args, cwd, state)
    if program == "gh":
        while args[:1] in (["-R"], ["--repo"]):
            args = args[2:]
        if args[:2] == ["pr", "merge"] or (
            args[:1] == ["api"] and any(re.search(r"pulls/\d+/merge$", a) for a in args)
        ):
            return (
                "ask",
                "Merging puts this change on the live site within a few minutes.",
            )
        return None
    if program == "npm" and args and not {"-g", "--global"} & set(args):
        if args[0] in ("install", "i", "ci", "add", "uninstall", "update"):
            return (
                "deny",
                "This project uses pnpm. npm breaks its installed packages; use pnpm.",
            )
    if (
        program in ("docker", "docker-compose")
        and "down" in args
        and {"-v", "--volumes"} & set(args)
    ):
        return (
            "ask",
            "This deletes stored data (the Redis volume), not just the containers.",
        )

    if "manage.py" in {a.rsplit("/", 1)[-1] for a in words}:
        start = next(i for i, a in enumerate(words) if a.endswith("manage.py"))
        sub = words[start + 1 :]
        if sub[:1] in (["flush"], ["sqlflush"]):
            return "ask", "This erases every row in the database."
        if sub[:1] == ["migrate"]:
            if any(e.startswith(("DATABASE_URL=", "DJANGO_ENV=prod")) for e in env):
                return "ask", (
                    "This changes a database chosen on the command line, which may be the live one. "
                    "Live migrations run by themselves when a pull request is merged."
                )
            if "zero" in sub:
                return (
                    "ask",
                    "This undoes every migration in the app and deletes its tables.",
                )
    if program == "psql" and any(DESTRUCTIVE_SQL.search(a) for a in args):
        return "ask", "This deletes data directly from the database."
    return None


def check_bash(command: str, cwd: str):
    try:
        commands = split_commands(command)
    except ValueError:  # unbalanced quotes: fall back to something cruder
        commands = [part.split() for part in re.split(r"&&|\|\||[;\n|]", command)]
    state: dict = {}
    results = [r for r in (check_simple_command(c, cwd, state) for c in commands) if r]
    return next((r for r in results if r[0] == "deny"), results[0] if results else None)


def main() -> None:
    payload = json.load(sys.stdin)
    tool_input = payload.get("tool_input", {})
    if payload.get("tool_name") == "Bash":
        result = check_bash(
            tool_input.get("command", ""), payload.get("cwd") or str(REPO)
        )
    else:
        result = check_file(tool_input.get("file_path", ""))
    if result:
        decision, reason = result
        print(
            json.dumps(
                {
                    "hookSpecificOutput": {
                        "hookEventName": "PreToolUse",
                        "permissionDecision": decision,
                        "permissionDecisionReason": reason,
                    }
                }
            )
        )


if __name__ == "__main__":
    main()
