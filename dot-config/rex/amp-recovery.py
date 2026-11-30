"""Track Amp's terminal-local thread pointer using Rex's pane/process events."""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import selectors
import subprocess
import sys
import time
from pathlib import Path
from uuid import UUID

spec = importlib.util.spec_from_file_location("agent_recovery", Path(__file__).with_name("agent-recovery.py"))
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


def terminal_record(cwd, tty):
    # Amp's per-checkout, per-terminal pointer. Never fall back to its global
    # checkout pointer: two panes can have different threads in the same cwd.
    checkout = hashlib.sha256(cwd.encode()).hexdigest()[:16]
    terminal = hashlib.sha256(("tty:" + tty).encode()).hexdigest()[:16]
    data = Path(os.getenv("XDG_DATA_HOME", str(Path.home() / ".local/share")))
    return data / "amp/last-threads" / f"{checkout}-{terminal}-interactive-session.json"


def watch(server, state):
    namespace = hashlib.sha256(recovery.unquote(server).encode()).hexdigest()[:24]
    directory = state / namespace
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    instance = recovery.call(server, "server.status", {})["instance_id"]
    # Scope the singleton to this server incarnation, so an old watcher still
    # shutting down cannot prevent restored shells from starting the new one.
    with (directory / f"amp-watcher-{instance}.lock").open("a") as singleton:
        try:
            fcntl.flock(singleton, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        tracked = {}
        help_cache = {}

        def rex(*args):
            return json.loads(subprocess.check_output(
                [recovery.REX, "--autostart=false", "-S", server, *args], text=True,
                stderr=subprocess.PIPE, timeout=5,
            ))

        def refresh(session, block):
            key = (session, block)
            process = rex("block", "call", "-s", session, "-b", block, "process")
            foreground = process.get("foreground")
            if not foreground:
                return
            pid = foreground["pid"]
            cwd = foreground.get("cwd")
            argv = recovery.process_arguments(pid)
            executable = foreground.get("invoked_path") or foreground.get("path")
            # On automatic recovery, Python is the foreground job's leader.
            # Inspect only its own direct child, not unrelated Amp processes.
            if any(Path(arg).name == "agent-recovery.py" for arg in argv[1:]):
                rows = subprocess.check_output(["/bin/ps", "-axo", "pid=,ppid=,comm="], text=True)
                for row in rows.splitlines():
                    child, parent, _ = row.split(None, 2)
                    if int(parent) == pid:
                        child_argv = recovery.process_arguments(int(child))
                        if Path(child_argv[0]).name == "amp":
                            pid, argv = int(child), child_argv
                            saved = recovery.record_path(state, server, session, block)
                            record = json.loads(saved.read_text())
                            executable, cwd = record["executable"], record["cwd"]
                            break
            if Path(argv[0]).name != "amp":
                old = tracked.get(key)
                # A live suspended Amp job is not an intentional exit. During
                # server shutdown there is no usable shell/foreground process.
                if old:
                    try:
                        os.kill(old["pid"], 0)
                    except ProcessLookupError:
                        path = recovery.record_path(state, server, session, block)
                        with path.with_suffix(".lock").open("a") as lock:
                            fcntl.flock(lock, fcntl.LOCK_EX)
                            record = json.loads(path.read_text()) if path.exists() else {}
                            if record.get("agent") == "amp" and record.get("instance_id") == instance:
                                record["active"] = False
                                recovery.save(path, record)
                        tracked.pop(key, None)
                return
            if tracked.get(key, {}).get("pid") == pid:
                return
            tty = subprocess.check_output(["/bin/ps", "-p", str(pid), "-o", "tty="], text=True).strip()
            if tty in {"??", "-"} or not cwd or not Path(cwd).is_dir():
                return
            started = subprocess.check_output(
                ["/bin/ps", "-p", str(pid), "-o", "lstart="], text=True,
                env=dict(os.environ, LC_ALL="C"),
            ).strip()
            if executable not in help_cache:
                help_cache[executable] = subprocess.check_output([executable, "--help"], text=True, timeout=5)
            flags = recovery.resume_arguments(argv, help_cache[executable], agent="amp")
            tracked[key] = {
                "pid": pid, "tty": tty, "cwd": cwd, "executable": executable,
                "launch_args": flags, "started": time.mktime(time.strptime(started)),
                "pointer": terminal_record(cwd, "/dev/" + tty),
            }

        def scan(session):
            for block in rex("block", "ls", "-s", session, "--json")["blocks"]:
                if block["creator_name"] == "com.superlogical.terminal":
                    safe_refresh(session, block["block_id"])

        def safe_refresh(session, block):
            try:
                refresh(session, block)
            except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
                print(f"Amp recovery: cannot inspect {block}: {error}", file=sys.stderr, flush=True)

        def sync():
            for (session, block), agent in list(tracked.items()):
                try:
                    try:
                        os.kill(agent["pid"], 0)
                    except ProcessLookupError:
                        safe_refresh(session, block)
                        continue
                    pointer = agent["pointer"]
                    # A recycled PTY may still have a pointer from its previous
                    # occupant. Capture only a file written by this invocation.
                    if not pointer.exists() or pointer.stat().st_mtime < agent["started"]:
                        continue
                    thread = json.loads(pointer.read_text())
                    if not isinstance(thread, str) or not re.fullmatch(r"T-[0-9a-f-]{36}", thread):
                        continue
                    UUID(thread[2:])
                    path = recovery.record_path(state, server, session, block)
                    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                    with path.with_suffix(".lock").open("a") as lock:
                        fcntl.flock(lock, fcntl.LOCK_EX)
                        previous = json.loads(path.read_text()) if path.exists() else {}
                        record = {
                            "agent": "amp", "conversation_id": thread, "cwd": agent["cwd"],
                            "executable": agent["executable"], "launch_args": agent["launch_args"],
                            "session_id": session, "block_id": block, "instance_id": instance,
                            "active": True,
                        }
                        if all(previous.get(k) == v for k, v in record.items()):
                            continue
                        record["updated_at"] = time.time()
                        recovery.save(path, record)
                except (OSError, ValueError, KeyError) as error:
                    print(f"Amp recovery: cannot capture {block}: {error}", file=sys.stderr, flush=True)

        events = subprocess.Popen(
            [recovery.REX, "--autostart=false", "-S", server, "events", "--all", "--json"],
            stdout=subprocess.PIPE, stderr=sys.stderr,
        )
        try:
            for session in rex("ls", "--json")["sessions"]:
                scan(session["session_id"])
            selector = selectors.DefaultSelector()
            selector.register(events.stdout, selectors.EVENT_READ)
            pending = b""
            while events.poll() is None:
                sync()
                if not selector.select(timeout=0.5):
                    continue
                chunk = os.read(events.stdout.fileno(), 65536)
                if not chunk:
                    break
                pending += chunk
                while b"\n" in pending:
                    line, pending = pending.split(b"\n", 1)
                    event = json.loads(line)
                    if event["type"] == "session_created":
                        scan(event["payload"]["session"]["session_id"])
                    elif event["type"] == "session_event":
                        payload = event["payload"]
                        session = payload["session_id"]
                        inner = payload["event"]
                        data = inner.get("payload", {})
                        if inner["type"] == "block_event" and data.get("name") in {
                            "process_changed", "program_status_changed", "title_changed",
                        }:
                            safe_refresh(session, data["block_id"])
                        elif inner["type"] == "block_closed":
                            tracked.pop((session, data["block_id"]), None)
        finally:
            if events.poll() is None:
                events.terminate()
            events.wait(timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", default=os.getenv("REX_SERVER"))
    parser.add_argument("--state-dir", type=Path, default=Path(os.getenv("XDG_STATE_HOME", str(Path.home() / ".local/state"))) / "rex/agent-recovery")
    args = parser.parse_args()
    if args.server and args.server.startswith("unix://"):
        try:
            watch(args.server, args.state_dir)
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print("Amp recovery watcher: " + str(error), file=sys.stderr)
