#!/usr/bin/env python3
"""PreToolUse guardrail for the Agentforce account assistant.

Claude Code runs this hook before every Bash, PowerShell, file and MCP tool
call. Exit code 0 lets the call through; exit code 2 blocks it and the text
on stderr is shown to the agent as the reason.

Adapted from salesforce-dev-pipeline. It fails closed: anything it cannot
parse or does not recognise is blocked. It enforces the project guardrails:

  G1  One org only. Every `sf` command that touches an org must name
      `--target-org`/`-o` equal to `orgAlias` in project.config.json.
  G2  No real deploy. Only `sf project deploy validate` (check-only, with
      tests) is allowed; `deploy start/quick/resume` are the human's.
  G3  No data changes. `sf data` writes, anonymous Apex and
      `sf project delete` are blocked.
  G6  Activating, publishing or creating an agent, and creating agent
      tests in the org, are the human's (`sf agent activate/deactivate/
      create/publish`, `sf agent test create`).
  G8  No credentials: `sf org display`, `sf org list auth`, CLI auth
      folders, keys and .env files are off limits.
  Git and gh are read-only for the agent: Carlos commits, pushes and merges.
  Files: the agent writes only force-app/, specs/ and runs/.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath

CONFIG_FILE = "project.config.json"

# --- sf command policy ------------------------------------------------------

# Allowed commands that talk to an org: they must target the dev org alias.
ORG_COMMANDS = {
    ("org", "list", "limits"),
    ("org", "list", "metadata-types"),
    ("org", "list", "metadata"),
    ("org", "list", "users"),
    ("data", "query"),
    ("sobject", "describe"),
    ("sobject", "list"),
    ("project", "retrieve", "start"),
    ("project", "deploy", "validate"),
    ("project", "deploy", "report"),
    ("apex", "run", "test"),
    ("apex", "get", "test"),
    ("limits", "api", "display"),
    ("agent", "preview"),
    ("agent", "preview", "start"),
    ("agent", "preview", "send"),
    ("agent", "preview", "end"),
    ("agent", "test", "run"),
    ("agent", "test", "resume"),
    ("agent", "test", "results"),
    ("agent", "test", "list"),
}

# Allowed commands that never need an org (or only list local aliases).
LOCAL_COMMANDS = {
    ("org", "list"),
    ("apex", "generate", "class"),
    ("apex", "generate", "trigger"),
    ("lightning", "generate", "component"),
    ("project", "generate", "manifest"),
    ("code-analyzer", "run"),
    ("code-analyzer", "rules"),
    ("code-analyzer", "config"),
    ("version",),
    ("help",),
}

# Blocked on purpose, with a reason the agent can act on. Checked before the
# allowlist so the message is specific; anything else is blocked as unknown.
BLOCKED_COMMANDS = [
    (("project", "deploy", "start"), "G2: real deploys are the human's job. Use `sf project deploy validate`."),
    (("project", "deploy", "quick"), "G2: quick deploy turns a validation into a real deploy."),
    (("project", "deploy", "resume"), "G2: resuming a deploy is a real deploy."),
    (("agent", "activate"), "G6: activating an agent is the human's job."),
    (("agent", "deactivate"), "G6: deactivating an agent is the human's job."),
    (("agent", "create"), "G6: the agent is built in Agentforce Builder by the human."),
    (("agent", "publish"), "G6: publishing an agent is the human's job."),
    (("agent", "test", "create"), "G6/G2: creating agent tests deploys metadata to the org; the human runs it."),
    (("agent",), "G6: this `sf agent` command is not on the allowlist."),
    (("project", "delete"), "G3: deleting metadata from an org is not allowed."),
    (("data",), "G3: data changes are not allowed. Only `sf data query` is."),
    (("apex", "run"), "G3: anonymous Apex can change data. Only `sf apex run test` is allowed."),
    (("org", "display"), "Prints access tokens."),
    (("org", "list", "auth"), "Prints auth details."),
    (("org", "login"), "Authorising orgs is the human's job (see docs/setup.md)."),
    (("org", "logout"), "Changing org auth is the human's job."),
    (("org", "create"), "Creating orgs is out of scope."),
    (("org", "delete"), "Deleting orgs is out of scope."),
    (("org", "open"), "Opens a browser session with a frontdoor token."),
    (("alias",), "G1: aliases decide which org is targeted; only the human changes them."),
    (("config",), "G1: CLI config can change the default org; only the human changes it."),
    (("auth",), "Changing org auth is the human's job."),
    (("plugins",), "Installing CLI plugins changes the toolchain; ask the human."),
    (("api",), "Raw API calls bypass the command allowlist."),
    (("package",), "Packaging is out of scope."),
]

TEST_LEVELS_OK = {"RunSpecifiedTests", "RunLocalTests", "RunAllTestsInOrg", "RunRelevantTests"}

SF_PROGRAMS = {"sf", "sf.cmd", "sf.exe", "sfdx", "sfdx.cmd", "sfdx.exe"}

# Any mention of the CLI as a word. Used to catch invocations hidden inside
# `bash -c "..."`, `$(...)`, scripts piped to a shell, and so on.
SF_MENTION = re.compile(r"(?<![\w./\\-])sf(?:dx)?(?:\.cmd|\.exe)?(?=\s|$|[;&|)'\"`])")

def split_segments(command: str) -> list[str]:
    """Split on &&, ||, ;, | and newlines that are outside quotes. Unbalanced quotes
    leave the rest as one segment, which shlex then refuses (fail closed)."""
    segments, buf, quote, i = [], [], None, 0
    while i < len(command):
        c = command[i]
        if quote:
            if c == "\\" and quote == '"' and i + 1 < len(command):
                buf.append(command[i : i + 2])
                i += 2
                continue
            if c == quote:
                quote = None
            buf.append(c)
        elif c in "'\"":
            quote = c
            buf.append(c)
        elif command.startswith(("&&", "||"), i):
            segments.append("".join(buf))
            buf = []
            i += 2
            continue
        elif c in ";|\n":
            segments.append("".join(buf))
            buf = []
        else:
            buf.append(c)
        i += 1
    segments.append("".join(buf))
    return segments
ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")

# --- other shell policy -----------------------------------------------------

SALESFORCE_HOST = re.compile(r"(salesforce\.com|force\.com|salesforce-setup\.com|cloudforce\.com)", re.I)
HTTP_CLIENT = re.compile(r"(?<![\w-])(curl|wget|Invoke-RestMethod|Invoke-WebRequest|irm|iwr|http|httpie)(?![\w-])", re.I)
HTTP_WRITE = re.compile(
    r"(-X\s*(POST|PUT|PATCH|DELETE)|--request\s+(POST|PUT|PATCH|DELETE)|-Method\s+(Post|Put|Patch|Delete)"
    r"|(?<![\w-])(-d|--data\S*|-F|--form|-Body|-InFile)(?![\w-]))",
    re.I,
)

SECRET_PATH = re.compile(
    r"(?:^|[\s/\\\"'=])(?:\.sfdx?|\.sf)(?:[/\\]|$|\s)"  # CLI auth folders
    r"|(?:^|[\s/\\\"'=])\.env(?:\.[\w.-]+)?(?:$|\s|[\"'])"  # .env files
    r"|\.(?:key|pem|p12|pfx)(?:$|\s|[\"'])"  # key material
    r"|(?:^|[\s/\\\"'=])(?:id_rsa|id_ed25519)(?:$|\s)",
    re.I,
)

# --- MCP policy -------------------------------------------------------------

MCP_SALESFORCE = re.compile(r"salesforce|(?:^|_)sf(?:_|$)|sfdx", re.I)
MCP_WRITE_WORDS = re.compile(
    r"(create|update|delete|upsert|insert|deploy|execute|anonymous|run_apex|assign|activate|import|write|dml)",
    re.I,
)

# --- file policy ------------------------------------------------------------

WRITABLE_DIRS = ("force-app", "specs", "runs")
PROTECTED_DIRS = (".claude", ".github", ".git", ".sf", ".sfdx")
PROTECTED_FILES = (CONFIG_FILE,)
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
READ_TOOLS = {"Read", "Grep", "Glob", "NotebookRead"}


class Blocked(Exception):
    pass


def block(reason: str) -> None:
    raise Blocked(reason)


# --- helpers ----------------------------------------------------------------


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()).resolve()


def dev_org_alias() -> str:
    path = project_dir() / CONFIG_FILE
    try:
        alias = json.loads(path.read_text(encoding="utf-8"))["orgAlias"]
    except (OSError, ValueError, KeyError, TypeError):
        block(f"G1: cannot read orgAlias from {CONFIG_FILE}; org commands stay blocked until it exists.")
    if not isinstance(alias, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", alias):
        block(f"G1: orgAlias in {CONFIG_FILE} is not a plain alias.")
    return alias


def strip_redirections(words: list[str]) -> list[str]:
    out, skip = [], False
    for w in words:
        if skip:
            skip = False
            continue
        if re.fullmatch(r"\d*>>?|\d*<|&>|\d>&\d", w):
            skip = not re.fullmatch(r"\d>&\d", w)
            continue
        if re.match(r"^\d*>>?\S|^&>\S", w):
            continue
        out.append(w)
    return out


def split_words(segment: str) -> list[str]:
    try:
        return strip_redirections(shlex.split(segment, posix=True))
    except ValueError:
        block("Could not parse the command (unbalanced quotes).")
    return []  # unreachable


def flag_values(args: list[str], *names: str) -> list[str]:
    """Return every value given for the named flags (`--f v`, `--f=v`, `-o v`)."""
    values = []
    for i, a in enumerate(args):
        for n in names:
            if a == n:
                values.append(args[i + 1] if i + 1 < len(args) else "")
            elif n.startswith("--") and a.startswith(n + "="):
                values.append(a.split("=", 1)[1])
            elif not n.startswith("--") and a.startswith(n) and len(a) > len(n):
                values.append(a[len(n):].lstrip("="))
    return values


def command_path(args: list[str]) -> tuple[str, ...]:
    path = []
    for a in args:
        if a.startswith("-"):
            break
        path.append(a.lower())
    # `sf force:...` / `sf org:list` colon style
    if len(path) == 1 and ":" in path[0]:
        path = path[0].split(":")
    return tuple(path)


def starts_with(path: tuple[str, ...], prefix: tuple[str, ...]) -> bool:
    return path[: len(prefix)] == prefix


# --- sf -----------------------------------------------------------------------


def check_sf(program: str, args: list[str]) -> None:
    if program.lower().startswith("sfdx"):
        block("The legacy `sfdx` executable is not allowed; use `sf`.")

    if any(a in ("--help", "-h") for a in args) or args in ([], ["--version"], ["-v"]):
        return

    path = command_path(args)
    if path and path[0].startswith("force"):
        block("Legacy `force:` commands are not allowed; use the `sf` equivalents.")

    if any(a.startswith("--target-dev-hub") for a in args):
        block("G1: dev hub targeting is out of scope.")

    allowed_local = path in LOCAL_COMMANDS
    allowed_org = path in ORG_COMMANDS

    if not (allowed_local or allowed_org):
        for prefix, reason in BLOCKED_COMMANDS:
            if starts_with(path, prefix) and not (prefix == ("data",) and path == ("data", "query")):
                block(f"`sf {' '.join(path)}` is blocked. {reason}")
        block(f"`sf {' '.join(path) or '(no command)'}` is not on the pipeline allowlist.")

    targets = flag_values(args, "--target-org", "-o")
    alias = None
    if allowed_org or targets:
        alias = dev_org_alias()
        if not targets:
            block(f"G1: name the org explicitly with `--target-org {alias}` (default orgs are not trusted).")
        if any(t != alias for t in targets):
            block(f"G1: only the project org `{alias}` may be targeted (got: {', '.join(targets)}).")

    if path == ("project", "deploy", "validate"):
        levels = flag_values(args, "--test-level", "-l")
        if not levels:
            block("G2: validation must run tests: add `--test-level RunSpecifiedTests --tests <Class>`.")
        if any(level not in TEST_LEVELS_OK for level in levels):
            block("G2: validation must run tests; NoTestRun is not allowed.")

    if path == ("project", "retrieve", "start") and flag_values(args, "--output-dir", "-r"):
        # retrieving outside the repo layout could overwrite protected files
        for d in flag_values(args, "--output-dir", "-r"):
            check_write_path(d, tool="sf project retrieve start --output-dir")


def find_sf_invocation(words: list[str]) -> tuple[str, list[str]] | None:
    i = 0
    while i < len(words) and ENV_ASSIGN.match(words[i]):
        name = words[i].split("=", 1)[0].upper()
        if name.startswith(("SF_", "SFDX_")):
            block(f"Setting {name} on the command line can change the target org or auth; not allowed.")
        i += 1
    rest = words[i:]
    if rest and rest[0] == "npx":
        rest = rest[1:]
        while rest and rest[0].startswith("-"):
            rest = rest[1:]
    if rest and rest[0] in ("&", "call", "cmd", "cmd.exe"):
        rest = rest[1:]
    if rest:
        prog = PureWindowsPath(PurePosixPath(rest[0]).name).name.lower()
        if prog in SF_PROGRAMS:
            return prog, rest[1:]
    return None


def check_shell(command: str) -> None:
    if not isinstance(command, str):
        block("Shell command is missing.")

    if SECRET_PATH.search(command):
        block("G4: CLI auth files, keys and .env files are off limits.")

    if HTTP_CLIENT.search(command) and SALESFORCE_HOST.search(command) and HTTP_WRITE.search(command):
        block("G3: raw HTTP writes to Salesforce are not allowed.")

    mentions = len(SF_MENTION.findall(command))
    found = 0
    for segment in split_segments(command):
        segment = segment.strip()
        if not segment:
            continue
        words = split_words(segment)
        inv = find_sf_invocation(words)
        if inv:
            found += 1
            check_sf(*inv)
        else:
            check_tools(words)

    if mentions > found:
        block(
            "Found `sf` in a place the guard cannot check (subshell, script, variable). "
            "Run each `sf` command directly."
        )


# --- git and gh -----------------------------------------------------------------

GIT_READ = {"status", "diff", "log", "show", "branch", "rev-parse", "ls-files", "fetch", "remote",
            "blame", "grep", "describe", "merge-base", "reflog", "shortlog", "cat-file", "ls-remote",
            "show-ref", "for-each-ref"}
GH_ALLOWED = {("pr", "view"), ("pr", "checks"), ("pr", "status"), ("pr", "list"), ("pr", "diff"),
              ("auth", "status"), ("run", "list"), ("run", "view"), ("run", "watch")}


def git_subcommand(args: list[str]) -> tuple[str, list[str]]:
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-c":
            value = args[i + 1].lower() if i + 1 < len(args) else ""
            if value.startswith(("core.hookspath", "core.sshcommand", "core.worktree", "alias.")):
                block("Git options that redirect hooks, ssh or the work tree are not allowed.")
            i += 2
            continue
        if a == "-C" or a.startswith(("--git-dir", "--work-tree")):
            block("Run git in the repository itself (no -C, --git-dir or --work-tree).")
        if a.startswith("-"):
            i += 1
            continue
        return a.lower(), args[i + 1:]
    return "", []


def check_git(args: list[str]) -> None:
    sub, rest = git_subcommand(args)
    if not sub:
        return
    branch_writes = ("-D", "-d", "--delete", "-m", "-M", "--move", "-c", "-C", "--copy", "-f", "--force",
                     "-u", "--set-upstream-to", "--unset-upstream", "--edit-description")
    if sub == "branch" and (any(not a.startswith("-") for a in rest) or any(a in branch_writes for a in rest)):
        block("Git is read-only for the agent: Carlos creates, renames and deletes branches.")
    if sub in GIT_READ:
        return
    block(f"`git {sub}` changes the repository; Carlos commits, pushes and merges.")


def check_gh(args: list[str]) -> None:
    pos = [a for a in args if not a.startswith("-")]
    key = tuple(a.lower() for a in pos[:2])
    if key not in GH_ALLOWED:
        block(f"`gh {' '.join(key) or ''}` is not allowed; gh is read-only for the agent. "
              "Carlos opens and merges pull requests.")


def check_tools(words: list[str]) -> None:
    i = 0
    while i < len(words) and ENV_ASSIGN.match(words[i]):
        name = words[i].split("=", 1)[0].upper()
        if name.startswith("GIT_") and name not in ("GIT_TERMINAL_PROMPT",):
            block(f"Setting {name} can redirect git; not allowed.")
        i += 1
    rest = words[i:]
    if not rest:
        return
    prog = PureWindowsPath(PurePosixPath(rest[0]).name).name.lower()
    if prog in ("git", "git.exe"):
        check_git(rest[1:])
    elif prog in ("gh", "gh.exe"):
        check_gh(rest[1:])


# --- files --------------------------------------------------------------------


def resolve(path_str: str) -> Path:
    p = Path(os.path.expanduser(path_str))
    if not p.is_absolute():
        p = project_dir() / p
    return p.resolve()


def check_write_path(path_str: str, tool: str) -> None:
    if not path_str:
        block(f"{tool}: missing file path.")
    root = project_dir()
    target = resolve(path_str)
    try:
        rel = target.relative_to(root)
    except ValueError:
        block(f"G4: {tool} outside the repository is not allowed ({path_str}).")
    parts = rel.parts
    if parts and parts[0] in PROTECTED_DIRS:
        block(f"G4: {parts[0]}/ is protected; the human changes it through a PR.")
    if rel.as_posix() in PROTECTED_FILES:
        block(f"G4: {rel.as_posix()} decides the target org; the human changes it.")
    if SECRET_PATH.search(" " + rel.as_posix()):
        block("G4: key and .env files are off limits.")
    if not parts or parts[0] not in WRITABLE_DIRS:
        block(
            f"G4: agents write only {', '.join(d + '/' for d in WRITABLE_DIRS)} "
            f"({rel.as_posix() or '.'} is changed by the human through a PR)."
        )


def check_read_path(path_str: str, tool: str) -> None:
    if path_str and SECRET_PATH.search(" " + str(path_str).replace("\\", "/")):
        block(f"G4: {tool} of CLI auth files, keys or .env files is not allowed.")


# --- entry point --------------------------------------------------------------


def evaluate(event: dict) -> None:
    tool = event.get("tool_name")
    data = event.get("tool_input") or {}
    if not isinstance(tool, str) or not isinstance(data, dict):
        block("Malformed hook input.")

    if tool in ("Bash", "PowerShell"):
        check_shell(data.get("command"))
    elif tool in WRITE_TOOLS:
        check_write_path(data.get("file_path") or data.get("notebook_path") or "", tool)
    elif tool in READ_TOOLS:
        target = data.get("file_path") or data.get("path") or ""
        if tool == "Glob":
            target = f"{target} {data.get('pattern') or ''}"
        check_read_path(target, tool)
    elif tool.startswith("mcp__"):
        if MCP_SALESFORCE.search(tool) and MCP_WRITE_WORDS.search(tool):
            block(f"G3: MCP tool {tool} can change an org; not allowed.")


def read_event() -> dict:
    """Claude Code sends UTF-8 JSON. Read bytes: on Windows the default stdin encoding is the
    ANSI code page, which corrupts paths such as 'Área de Trabalho'."""
    raw = sys.stdin.buffer.read()
    return json.loads(raw.decode("utf-8-sig") or "{}")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        event = read_event()
        if not isinstance(event, dict):
            block("Malformed hook input.")
        evaluate(event)
    except Blocked as exc:
        print(f"[guard_sf] BLOCKED: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # fail closed on any bug
        print(f"[guard_sf] BLOCKED: guard error ({type(exc).__name__}: {exc})", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
