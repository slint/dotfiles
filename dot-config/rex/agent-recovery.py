"""Record agent identity and launch options; resume agents in restored Rex panes."""
import argparse
import ctypes
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote
from uuid import UUID

REX = "/Applications/Rex Beta.app/Contents/Helpers/Rex Server.rex/Contents/MacOS/rex"


def resource_id(value, prefix):
    if not value.startswith(prefix + ":"):
        raise ValueError("Expected a full Rex " + prefix + " ID")
    return str(UUID(value.split(":", 1)[1]))


def record_path(state, server, session, block):
    if not server.startswith("unix://"):
        raise ValueError("Agent recovery currently supports local Rex servers only")
    namespace = hashlib.sha256(unquote(server).encode()).hexdigest()[:24]
    return state / namespace / resource_id(session, "session") / (resource_id(block, "block") + ".json")


def save(path, record):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".capture-")
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(record, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def call(server, method, data):
    result = subprocess.run(
        [REX, "--autostart=false", "--timeout", "3s", "-S", server,
         "api", "call", method, json.dumps(data)],
        capture_output=True, text=True, timeout=5, check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr.strip())
    return json.loads(result.stdout)


def process_arguments(pid):
    # macOS KERN_PROCARGS2 preserves argument boundaries, unlike `ps ... args`.
    libc = ctypes.CDLL(None, use_errno=True)
    data = ctypes.create_string_buffer(262144)
    size = ctypes.c_size_t(len(data))
    mib = (ctypes.c_int * 3)(1, 49, pid)
    if libc.sysctl(mib, 3, data, ctypes.byref(size), None, 0):
        raise OSError(ctypes.get_errno(), "Cannot read agent launch arguments")
    raw = data.raw[:size.value]
    argc = struct.unpack_from("i", raw)[0]
    start = raw.index(b"\0", 4)
    while raw[start] == 0:
        start += 1
    return [os.fsdecode(arg) for arg in raw[start:].split(b"\0")[:argc]]


def claude_launch():
    # Walk our ancestors so another pane's process cannot be captured.
    pid = os.getppid()
    while pid > 1:
        argv = process_arguments(pid)
        if Path(argv[0]).name == "claude":
            return argv
        parent = subprocess.run(
            ["/bin/ps", "-p", str(pid), "-o", "ppid="],
            capture_output=True, text=True, check=True, timeout=2,
        )
        pid = int(parent.stdout.strip())
    raise ValueError("Capture hook has no Claude ancestor; launch options were not saved")


def resume_arguments(argv, help_text, *, agent="claude"):
    # Read option arity from this installed CLI, rather than guessing where
    # multi-value settings end and the original positional prompt begins.
    specs = {}
    option_help = help_text.split("\nOptions:", 1)[1]
    option_help = re.split(r"\n(?:Commands|Environment variables):", option_help, maxsplit=1)[0]
    for line in option_help.splitlines():
        if not re.match(r"^  -", line):
            continue
        declaration = re.split(r"\s{2,}", line.strip(), maxsplit=1)[0]
        arity = "none"
        if "<" in declaration:
            arity = "many" if "...>" in declaration else "one"
        elif "[" in declaration:
            arity = "optional"
        for flag in re.findall(r"--?[\w-]+", declaration):
            specs[flag] = arity
    # These select/create a conversation or another terminal/worktree. Recovery
    # already has the exact conversation, directory and pane to use instead.
    omit = {"-c", "--continue", "-r", "--resume", "--session-id", "--fork-session",
            "--from-pr", "--teleport", "-w", "--worktree", "--tmux"}
    unsupported = {"-p", "--print", "--bg", "--background", "--cloud", "--desktop"}
    if agent == "amp":
        specs.update({"--last": "none", "--pick": "none"})
        omit = {"--last", "--pick"}
        unsupported = {"-x", "--execute", "-ox", "--orb-execute", "--no-tui"}
    result = []
    i = 1
    while i < len(argv):
        token = argv[i]
        flag, equals, _ = token.partition("=")
        if token == "--":
            break  # Everything after this is the original prompt.
        if not token.startswith("-"):
            i += 1  # Never replay a positional prompt.
            continue
        if flag in unsupported or flag not in specs:
            raise ValueError("Cannot automatically recover " + agent + " launch option " + flag)
        end = i + 1
        if not equals and specs[flag] != "none":
            while end < len(argv) and not argv[end].startswith("-"):
                end += 1
                if specs[flag] in {"one", "optional"}:
                    break
            if specs[flag] == "one" and end == i + 1:
                raise ValueError("Missing value for Claude launch option " + flag)
        if flag not in omit:
            result.extend(argv[i:end])
        i = end
    return result


def capture(path, server, session, block, payload):
    # Subagents share their parent's terminal, not its conversation identity.
    if payload.get("agent_id"):
        return
    conversation = str(UUID(payload["session_id"]))
    cwd = payload["cwd"]
    if not Path(cwd).is_absolute() or not Path(cwd).is_dir():
        raise ValueError("Claude's working directory is unavailable")
    try:
        argv = claude_launch()
        executable = shutil.which(argv[0])
        if not executable:
            raise ValueError("Claude executable is unavailable")
        help_text = subprocess.run(
            [executable, "--help"], capture_output=True, text=True, check=True, timeout=3,
        ).stdout
        launch_args = resume_arguments(argv, help_text)
    except (ValueError, OSError, subprocess.SubprocessError):
        if path.exists():
            previous = json.loads(path.read_text())
            previous["active"] = False
            save(path, previous)
        raise
    instance = call(server, "server.status", {})["instance_id"]
    save(path, {
        "agent": "claude", "conversation_id": conversation, "cwd": cwd,
        "executable": executable, "launch_args": launch_args,
        "session_id": session, "block_id": block, "instance_id": instance,
        "active": True, "updated_at": time.time(),
    })


def finish(path, payload):
    # SIGTERM/server shutdown is reported as "other": preserve that record.
    # Explicit exits also work in shells opened before the precmd hook existed.
    if payload.get("reason") not in {"prompt_input_exit", "logout", "clear", "resume"} or not path.exists():
        return
    if payload.get("agent_id"):
        return
    record = json.loads(path.read_text())
    if record["conversation_id"] == payload.get("session_id"):
        record["active"] = False
        save(path, record)


def shell_ready(path, server, session, block):
    if not path.exists():
        return
    # Release the claim lock before launching: Claude's hook or Amp's watcher
    # needs to update this record while the resumed agent runs.
    with path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        record = json.loads(path.read_text())
        if not record.get("active"):
            return
        if record["session_id"] != session or record["block_id"] != block or record["agent"] not in {"claude", "amp"}:
            raise ValueError("Saved agent does not match this pane")
        instance = call(server, "server.status", {})["instance_id"]
        if record.get("instance_id") == instance:
            # This shell has reached a prompt after Claude exited normally.
            # Do not reopen that conversation on the next server restart.
            record["active"] = False
            save(path, record)
            return
        if not record.get("instance_id"):
            raise ValueError("Legacy recovery record has no server identity; not auto-launching it")
        if record.get("claimed_instance") == instance:
            return
        cwd = record["cwd"]
        if not Path(cwd).is_absolute() or not Path(cwd).is_dir():
            raise ValueError("Saved working directory no longer exists")
        agent = record["agent"]
        conversation = record["conversation_id"]
        if agent == "amp":
            if not re.fullmatch(r"T-[0-9a-f-]{36}", conversation):
                raise ValueError("Invalid saved Amp thread ID")
            UUID(conversation[2:])
            selection = ["threads", "continue", conversation]
        else:
            conversation = str(UUID(conversation))
            selection = ["--resume", conversation]
        executable = record.get("executable") or shutil.which(agent)
        if not executable or not Path(executable).is_file():
            raise ValueError(agent + " is not installed")
        # Claim once per server instance, including if startup fails. Never
        # loop on an expired/missing conversation at every shell prompt.
        record["claimed_instance"] = instance
        save(path, record)
    print("Rex: resuming " + agent + " conversation " + conversation, flush=True)
    env = dict(os.environ, REX_AGENT_RECOVERY_CHILD="1")
    try:
        subprocess.run([executable, *record.get("launch_args", []), *selection], cwd=cwd, env=env, check=False)
    except KeyboardInterrupt:
        pass
    # A normal return leaves the user at their shell. If the server is stopping,
    # leave the active record intact for the next restored shell instead.
    if call(server, "server.status", {})["instance_id"] == instance:
        with path.with_suffix(".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            latest = json.loads(path.read_text())
            latest["active"] = False
            save(path, latest)


def install_claude_hooks():
    """Merge our hooks into personal settings without copying them into Git."""
    config = Path(os.getenv("CLAUDE_CONFIG_DIR", str(Path.home() / ".claude"))) / "settings.json"
    settings = json.loads(config.read_text()) if config.exists() else {}
    script = Path.home() / ".config/rex/agent-recovery.py"
    python = shutil.which("python3") or sys.executable
    actions = {"SessionStart": "capture-claude", "CwdChanged": "capture-claude", "SessionEnd": "finish-claude"}
    hooks = settings.setdefault("hooks", {})
    for event, action in actions.items():
        groups = []
        for group in hooks.get(event, []):
            remaining = []
            for hook in group.get("hooks", []):
                try:
                    argv = shlex.split(hook.get("command", ""))
                except ValueError:
                    argv = []
                owned = (hook.get("type") == "command" and len(argv) == 3
                         and Path(argv[1]).parts[-3:] == (".config", "rex", "agent-recovery.py")
                         and argv[2] in actions.values())
                if not owned:
                    remaining.append(hook)
            if remaining == group.get("hooks", []):
                groups.append(group)
            elif remaining:
                groups.append(dict(group, hooks=remaining))
        groups.append({"hooks": [{"type": "command", "command": shlex.join([python, str(script), action]), "timeout": 5}]})
        hooks[event] = groups
    save(config, settings)
    print("Installed Rex recovery hooks in " + str(config))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["capture-claude", "finish-claude", "shell-ready", "install-claude-hooks"])
    parser.add_argument("--state-dir", type=Path, default=Path(os.getenv("XDG_STATE_HOME", str(Path.home() / ".local/state"))) / "rex/agent-recovery")
    parser.add_argument("--server", default=os.getenv("REX_SERVER", "unix://" + str(Path.home() / "Library/Application Support/rex/server.sock")))
    parser.add_argument("--session", default=os.getenv("REX_SESSION"))
    parser.add_argument("--block", default=os.getenv("REX_BLOCK"))
    args = parser.parse_args()
    if args.action == "install-claude-hooks":
        install_claude_hooks()
        return
    if not args.session or not args.block:
        return  # Shells and Claude sessions outside Rex are unaffected.
    if args.action == "shell-ready" and os.getenv("REX_AGENT_RECOVERY_CHILD"):
        return  # An agent's nested interactive shell is not a restored pane.
    try:
        path = record_path(args.state_dir, args.server, args.session, args.block)
        if args.action in {"capture-claude", "finish-claude"}:
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with path.with_suffix(".lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                payload = json.load(sys.stdin)
                if args.action == "capture-claude":
                    capture(path, args.server, args.session, args.block, payload)
                else:
                    finish(path, payload)
        else:
            shell_ready(path, args.server, args.session, args.block)
    except (ValueError, KeyError, OSError, TypeError, subprocess.SubprocessError) as error:
        print("Rex agent recovery: " + str(error), file=sys.stderr)
        # Neither a failed capture nor recovery may prevent using the shell.


if __name__ == "__main__":
    main()
