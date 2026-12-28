"""Adapters for trusted, local text workers."""

import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
import tomllib
import uuid
from datetime import UTC, datetime
from pathlib import Path

DEFAULT = {
    "oc": {"kind": "opencode", "command": ["opencode"]},
    "wb": {"kind": "codebuddy", "command": ["codebuddy"]},
}
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}")
MODEL = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_./:#-]{0,159}")
PREFIX = "Text-only task. Do not use tools. "


def workers(config=None):
    source = config or os.getenv("AGENTBRIDGE_CONFIG")
    path = (
        Path(source).expanduser()
        if source
        else Path.home() / ".config" / "agentbridge" / "config.toml"
    )
    table = {k: {**v, "command": v["command"].copy()} for k, v in DEFAULT.items()}
    if source or path.exists():
        with open(path, "rb") as stream:
            doc = tomllib.load(stream)
        if set(doc) != {"workers"} or not isinstance(doc["workers"], dict):
            raise ValueError("expected [workers.NAME] tables")
        for key, item in doc["workers"].items():
            if (
                not NAME.fullmatch(key)
                or key in {"both", "list"}
                or not isinstance(item, dict)
            ):
                raise ValueError("invalid worker name or table")
            if set(item) - {"kind", "model", "command"}:
                raise ValueError("unknown worker setting")
            if key not in table and "kind" not in item:
                raise ValueError("custom worker needs kind")
            table[key] = {**table.get(key, {}), **item}
    for item in table.values():
        cmd = item.get("command")
        if (
            not isinstance(cmd, list)
            or not cmd
            or not all(isinstance(x, str) and x for x in cmd)
        ):
            raise ValueError("command must be a nonempty array of strings")
        if item.get("kind") not in ("opencode", "codebuddy", "text", "json"):
            raise ValueError("unknown worker kind")
        if "model" in item and (
            not isinstance(item["model"], str) or not MODEL.fullmatch(item["model"])
        ):
            raise ValueError("invalid model")
    return table


def executable(cmd):
    binary = shutil.which(cmd[0])
    if not binary:
        raise ValueError("CLI not found. Check PATH or configure an absolute path.")
    return [os.path.abspath(binary), *cmd[1:]]


def prepare(spec, model, title):
    cmd = executable(spec["command"])
    env = os.environ.copy()
    kind = spec["kind"]
    if kind == "opencode":
        env.update(
            OPENCODE_CONFIG_CONTENT=json.dumps(
                {"permission": {"*": "deny"}, "share": "disabled"}
            ),
            OPENCODE_DISABLE_PROJECT_CONFIG="true",
            OPENCODE_DISABLE_CLAUDE_CODE="true",
        )
        cmd += ["run", "--format", "json", "--title", title]
    elif kind == "codebuddy":
        env.update(
            CODEBUDDY_DISABLE_IDE="1", CODEBUDDY_CODE_DISABLE_BACKGROUND_TASKS="1"
        )
        cmd += [
            "-p",
            "--tools",
            "",
            "--strict-mcp-config",
            "--no-session-persistence",
            "--setting-sources",
            "user",
            "--output-format",
            "json",
        ]
    if model:
        if kind in ("text", "json"):
            env["AGENTBRIDGE_MODEL"] = model
        else:
            cmd += ["--model", model]
    return cmd, env


def invoke(cmd, env, prompt, timeout):
    with tempfile.TemporaryDirectory(
        prefix="agentbridge-", ignore_cleanup_errors=True
    ) as cwd:
        options = (
            {"creationflags": subprocess.CREATE_NO_WINDOW}
            if os.name == "nt"
            else {"start_new_session": True}
        )
        with subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            **options,
        ) as proc:
            try:
                out, _ = proc.communicate(prompt.encode(), timeout=timeout)
            except (subprocess.TimeoutExpired, KeyboardInterrupt):
                try:
                    if os.name == "nt":
                        subprocess.run(
                            ["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                            check=False,
                            capture_output=True,
                            timeout=5,
                        )
                    else:
                        os.killpg(proc.pid, signal.SIGKILL)
                except (OSError, subprocess.TimeoutExpired):
                    pass
                proc.kill()
                raise
            if proc.returncode:
                raise RuntimeError(
                    f"CLI exited with status {proc.returncode}. Check login and model access."
                )
    return out.decode("utf-8-sig").strip()


def parse(raw, kind, result):
    if kind == "text":
        return raw
    if not raw:
        raise ValueError("empty CLI response")
    try:
        obj = json.loads(raw)
        events = obj if isinstance(obj, list) else [obj]
    except json.JSONDecodeError:
        events = []
        for line in raw.splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    chunks = []
    for event in events:
        if not isinstance(event, dict):
            continue
        part = event.get("part")
        if not isinstance(part, dict):
            part = {}
        sid = event.get("sessionID") or event.get("session_id") or part.get("sessionID")
        if isinstance(sid, str):
            result["session_id"] = sid
        if event.get("is_error") or event.get("error") or event.get("type") == "error":
            raise RuntimeError("Worker reported an error. Check the CLI directly.")
        if kind == "opencode":
            value = part.get("text") if event.get("type") == "text" else None
        else:
            value = event.get("result" if kind == "codebuddy" else "text")
        if isinstance(value, str):
            chunks.append(value)
    if not chunks and "Authentication required" in raw:
        raise RuntimeError("CLI login required")
    return "".join(chunks).strip()


def delegate(worker, prompt, model=None, timeout=150, *, config=None, log_dir=None):
    """Run one task. Return a JSON-compatible result, including failures."""
    start = time.monotonic()
    now = datetime.now(UTC)
    title = f"AgentBridge-{now:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:12]}"
    result = {"worker": worker, "title": title, "started_at": now.isoformat()}
    instruction = prompt
    try:
        spec = workers(config).get(worker)
        if not spec:
            raise ValueError("unknown worker")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("empty task")
        if not isinstance(timeout, int) or not 1 <= timeout <= 3600:
            raise ValueError("timeout must be 1 to 3600 seconds")
        if model is None:
            model = spec.get("model")
        if model is not None and (
            not isinstance(model, str) or not MODEL.fullmatch(model)
        ):
            raise ValueError("invalid model")
        result["requested_model"] = model
        cmd, env = prepare(spec, model, title)
        if spec["kind"] in ("opencode", "codebuddy"):
            instruction = PREFIX + prompt
        raw = invoke(cmd, env, instruction, timeout)
        text = parse(raw, spec["kind"], result)
        if not text:
            raise RuntimeError("no text returned. Check CLI output format and login.")
        result["text"] = text
    except subprocess.TimeoutExpired:
        result["error"] = "timeout"
    except (ValueError, OSError, RuntimeError) as exc:
        result["error"] = str(exc)
    result["elapsed_seconds"] = round(time.monotonic() - start, 3)
    if log_dir:
        try:
            folder = Path(log_dir).expanduser()
            folder.mkdir(exist_ok=True, parents=True, mode=0o700)
            path = folder / (title + ".json")
            with open(
                path, "x", encoding="utf8", opener=lambda p, f: os.open(p, f, 0o600)
            ) as stream:
                json.dump(
                    dict(result, instruction=instruction),
                    stream,
                    ensure_ascii=False,
                    indent=2,
                )
            result["log"] = str(path)
        except OSError:
            result["log_error"] = "log unavailable"
    return result
