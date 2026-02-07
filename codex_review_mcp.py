#!/usr/bin/env python3
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Optional


SERVER_NAME = "codex-review-wrapper"
SERVER_VERSION = "0.1.0"
DEFAULT_PROTOCOL_VERSION = "2025-06-18"


def read_message() -> Optional[Dict[str, Any]]:
    headers: Dict[str, str] = {}
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        decoded = line.decode("utf-8", errors="replace").strip()
        if not decoded or ":" not in decoded:
            continue
        key, value = decoded.split(":", 1)
        headers[key.strip().lower()] = value.strip()

    content_length = headers.get("content-length")
    if content_length is None:
        return None

    try:
        body_len = int(content_length)
    except ValueError:
        return None

    body = sys.stdin.buffer.read(body_len)
    if not body:
        return None

    try:
        return json.loads(body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return None


def write_message(payload: Dict[str, Any]) -> None:
    content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    header = f"Content-Length: {len(content)}\r\n\r\n".encode("ascii")
    sys.stdout.buffer.write(header)
    sys.stdout.buffer.write(content)
    sys.stdout.buffer.flush()


def make_result(message_id: Any, result: Any) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": message_id, "result": result}


def make_error(message_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": message_id,
        "error": {
            "code": code,
            "message": message,
        },
    }


def tool_schema() -> Dict[str, Any]:
    return {
        "name": "codex",
        "description": "Run Codex CLI as a callable tool. Currently supports `review` subcommand.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "subcommand": {
                    "type": "string",
                    "description": "Codex subcommand to run.",
                    "enum": ["review"],
                    "default": "review",
                },
                "prompt": {
                    "type": "string",
                    "description": "Optional review instruction passed as [PROMPT].",
                },
                "cd": {
                    "type": "string",
                    "description": "Project directory passed to --cd (defaults to current directory).",
                },
                "base": {
                    "type": "string",
                    "description": "Base branch for --base.",
                },
                "commit": {
                    "type": "string",
                    "description": "Single commit SHA for --commit.",
                },
                "uncommitted": {
                    "type": "boolean",
                    "description": "Whether to include --uncommitted.",
                    "default": True,
                },
                "title": {
                    "type": "string",
                    "description": "Optional title passed to --title.",
                },
                "config": {
                    "type": "array",
                    "description": "Extra -c key=value config overrides.",
                    "items": {"type": "string"},
                },
                "timeout_seconds": {
                    "type": "integer",
                    "description": "Command timeout in seconds.",
                    "default": 600,
                    "minimum": 10,
                    "maximum": 7200,
                },
            },
            "additionalProperties": False,
        },
    }


def run_codex_review(arguments: Dict[str, Any]) -> Dict[str, Any]:
    subcommand = str(arguments.get("subcommand") or "review").strip().lower()
    if subcommand != "review":
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Unsupported subcommand: {subcommand}. Supported: review",
                }
            ],
            "isError": True,
        }

    prompt = arguments.get("prompt")
    cd = arguments.get("cd") or str(Path.cwd())
    base = arguments.get("base")
    commit = arguments.get("commit")
    uncommitted = arguments.get("uncommitted", True)
    title = arguments.get("title")
    config_overrides = arguments.get("config") or []

    timeout_seconds = arguments.get("timeout_seconds", 600)
    try:
        timeout_seconds = int(timeout_seconds)
    except (TypeError, ValueError):
        timeout_seconds = 600
    timeout_seconds = max(10, min(timeout_seconds, 7200))

    cmd = ["codex", subcommand, "--cd", cd]

    for cfg in config_overrides:
        if isinstance(cfg, str) and cfg.strip():
            cmd.extend(["-c", cfg.strip()])

    if base:
        cmd.extend(["--base", str(base)])
    if commit:
        cmd.extend(["--commit", str(commit)])
    if uncommitted:
        cmd.append("--uncommitted")
    if title:
        cmd.extend(["--title", str(title)])
    if prompt:
        cmd.append(str(prompt))

    try:
        completed = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except FileNotFoundError:
        return {
            "content": [{"type": "text", "text": "`codex` command not found in PATH."}],
            "isError": True,
        }
    except subprocess.TimeoutExpired:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"`codex review` timed out after {timeout_seconds}s.",
                }
            ],
            "isError": True,
        }

    output = (completed.stdout or "").strip()
    if not output:
        output = "(no output)"

    text = f"$ {' '.join(cmd)}\n\n{output}"
    is_error = completed.returncode != 0

    return {
        "content": [{"type": "text", "text": text}],
        "isError": is_error,
    }


def handle_request(request: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    method = request.get("method")
    message_id = request.get("id")
    params = request.get("params") or {}

    if method == "initialize":
        client_version = params.get("protocolVersion")
        protocol_version = client_version if isinstance(client_version, str) else DEFAULT_PROTOCOL_VERSION
        return make_result(
            message_id,
            {
                "protocolVersion": protocol_version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        )

    if method == "notifications/initialized":
        return None

    if method == "tools/list":
        return make_result(message_id, {"tools": [tool_schema()]})

    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if tool_name not in {"codex", "codex_review"}:
            return make_error(message_id, -32602, f"Unknown tool: {tool_name}")
        if not isinstance(arguments, dict):
            return make_error(message_id, -32602, "Tool arguments must be an object")
        return make_result(message_id, run_codex_review(arguments))

    if method == "shutdown":
        return make_result(message_id, None)

    if method == "exit":
        return None

    if message_id is not None:
        return make_error(message_id, -32601, f"Method not found: {method}")
    return None


def main() -> int:
    while True:
        request = read_message()
        if request is None:
            break
        response = handle_request(request)
        if response is not None:
            write_message(response)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
