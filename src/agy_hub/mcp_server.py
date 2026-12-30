"""Pure-stdlib stdio MCP server & Antigravity MCP App host for Qualixar Antigravity Model Hub.

Exposes:
- hub_dashboard  (MCP App UI entrypoint for aux_pane + global sidebar)
- hub_status     (live mode, loopback ports, per-process RAM, boot autostart check)
- hub_models     (all verified models + real context windows — zero secrets)
- hub_doctor     (security & reliability audit including agy-byom >= 1.6.0 guard)
- hub_mode       (on / off / stop safe mode switch)
- hub_refresh    (sync real context windows or run full tool-call discovery)
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import Any

from . import REPO_URL, __version__
from . import cli as _cli_mod
from . import config as _cfg_mod
from . import discovery as _disc_mod
from . import doctor as _doc_mod
from . import process as _proc_mod

_LAST_MTIME: float = 0.0


def _hot_reload_if_changed() -> None:
    """Hot-reload agy_hub modules if source files changed on disk so MCP never serves stale logic."""
    global _LAST_MTIME
    pkg_dir = Path(__file__).resolve().parent
    try:
        latest = max(p.stat().st_mtime for p in pkg_dir.glob("*.py"))
    except OSError:
        return
    if _LAST_MTIME == 0.0:
        _LAST_MTIME = latest
        return
    if latest > _LAST_MTIME:
        _LAST_MTIME = latest
        for mod in (_cfg_mod, _proc_mod, _disc_mod, _doc_mod, _cli_mod):
            try:
                importlib.reload(mod)
            except Exception:
                pass

APP_URI = "ui://model-hub/dashboard.html"
APP_MIME = "text/html;profile=mcp-app"
PROTOCOL_VERSION = "2024-11-05"


def _dashboard_html() -> str:
    root = Path(__file__).resolve().parents[2]
    html_path = root / "ui" / "dashboard.html"
    if html_path.is_file():
        return html_path.read_text(encoding="utf-8")
    return "<!doctype html><html><body><h1>Qualixar Antigravity Model Hub</h1></body></html>"


def list_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": "hub_dashboard",
            "title": "Model Hub Dashboard",
            "description": "Open the interactive Qualixar Model Hub dashboard showing live loopback ports, RAM, verified models with real context windows, health checks, and mode controls.",
            "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            "_meta": {
                "ui": {"resourceUri": APP_URI, "visibility": ["model", "app"]},
                "com.google.antigravity/ui": {
                    "entrypoints": [
                        {"type": "aux_pane", "title": "Model Hub"},
                        {"type": "global", "title": "Model Hub"},
                    ]
                },
            },
        },
        {
            "name": "hub_status",
            "title": "Hub Status",
            "description": "Return current Model Hub mode (DEFAULT vs HUB), loopback ports (24180, 20128, 3001), RAM per process, last tool-call test age, and boot-autostart cleanliness.",
            "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
            "_meta": {"ui": {"visibility": ["model", "app"]}},
        },
        {
            "name": "hub_models",
            "title": "List Verified Models",
            "description": "Return all verified route-prefixed models (OR ·, Omni ·, Free ·) with their real contextWindow and maxOutput limits. Never returns API keys or secrets.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "provider": {"type": "string", "description": "Optional filter: openrouter, omniroute, freellmapi, ollama"},
                },
                "additionalProperties": False,
            },
            "_meta": {"ui": {"visibility": ["model", "app"]}},
        },
        {
            "name": "hub_doctor",
            "title": "Run Hub Doctor",
            "description": "Run read-only security & reliability checks: agy-byom >= 1.6.0 (32 MiB truncation fix), loopback binding, OmniRoute HTTP 401 lock, 0600 permissions, zero boot autostart, context-window cache, multimodal vision configuration, and optional live PNG vision probe.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "probe_vision": {
                        "type": "boolean",
                        "default": False,
                        "description": "When true, sends a real 64x64 red PNG through 127.0.0.1:24180 to verify the vision model actually sees image pixels.",
                    }
                },
                "additionalProperties": False,
            },
            "_meta": {"ui": {"visibility": ["model", "app"]}},
        },
        {
            "name": "hub_mode",
            "title": "Switch Hub Mode",
            "description": "Switch Model Hub mode safely: 'on' starts loopback routers and syncs passing models, 'off' removes router models cleanly, 'stop' stops routers once Antigravity has restarted.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["on", "off", "stop"]},
                    "skip_refresh": {"type": "boolean", "default": False},
                },
                "required": ["action"],
                "additionalProperties": False,
            },
            "_meta": {"ui": {"visibility": ["model", "app"]}},
        },
        {
            "name": "hub_refresh",
            "title": "Refresh Model Catalog & Context Windows",
            "description": "Refresh real contextWindow/maxOutput metadata quickly (windows_only=true) or run full live tool-call discovery across all configured routers (windows_only=false).",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "windows_only": {"type": "boolean", "default": True},
                    "cap": {"type": "integer", "minimum": 1, "maximum": 30},
                },
                "additionalProperties": False,
            },
            "_meta": {"ui": {"visibility": ["model", "app"]}},
        },
    ]


def list_resources() -> list[dict[str, Any]]:
    return [
        {
            "uri": APP_URI,
            "name": "Qualixar Model Hub Dashboard",
            "description": "Interactive side-pane and sidebar dashboard for Qualixar Antigravity Model Hub",
            "mimeType": APP_MIME,
            "_meta": {"ui": {"prefersBorder": False}},
        }
    ]


def _dashboard_snapshot() -> dict[str, Any]:
    _hot_reload_if_changed()
    doc = _doc_mod.run_doctor()
    models = _cfg_mod.read_models_redacted()
    return {
        "version": __version__,
        "repoUrl": REPO_URL,
        "status": doc["status"],
        "doctor": {"overall": doc["overall"], "checks": doc["checks"]},
        "models": models,
    }


def call_tool(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    _hot_reload_if_changed()
    args = arguments if isinstance(arguments, dict) else {}
    if name == "hub_dashboard":
        snap = _dashboard_snapshot()
        st = snap["status"]
        mode_lbl = "HUB ON" if st["mode"] == "HUB" else "HUB OFF"
        summary = (
            f"Qualixar Model Hub v{__version__} | Mode: {mode_lbl} | "
            f"Verified models: {len(snap['models'])} | Doctor: {snap['doctor']['overall']} | "
            f"RAM: {st['totalRamMb']} MB"
        )
        return {"content": [{"type": "text", "text": summary}], "structuredContent": snap}

    if name == "hub_status":
        st = _proc_mod.get_status()
        return {"content": [{"type": "text", "text": json.dumps(st, indent=2)}], "structuredContent": st}

    if name == "hub_models":
        rows = _cfg_mod.read_models_redacted()
        prov = str(args.get("provider") or "").strip().lower()
        if prov:
            rows = [r for r in rows if r["provider"].lower() == prov]
        payload = {"count": len(rows), "models": rows}
        return {"content": [{"type": "text", "text": json.dumps(payload, indent=2)}], "structuredContent": payload}

    if name == "hub_doctor":
        res = _doc_mod.run_doctor(probe_vision_live=bool(args.get("probe_vision", False)))
        return {"content": [{"type": "text", "text": json.dumps(res, indent=2)}], "structuredContent": res}

    if name == "hub_mode":
        action = str(args.get("action") or "").strip().lower()
        if action == "on":
            res = _cli_mod.cmd_on(skip_refresh=bool(args.get("skip_refresh", False)))
        elif action == "off":
            res = _cli_mod.cmd_off()
        elif action == "stop":
            res = _proc_mod.stop_servers(force=False)
        else:
            return {
                "isError": True,
                "content": [{"type": "text", "text": f"Unknown action: {action!r}. Use on, off, or stop."}],
            }
        return {"content": [{"type": "text", "text": json.dumps(res, indent=2)}], "structuredContent": res}

    if name == "hub_refresh":
        windows_only = bool(args.get("windows_only", True))
        cap = args.get("cap")
        res = _disc_mod.sync_windows_only() if windows_only else _disc_mod.refresh_models(cap=int(cap) if cap is not None else None)
        if res.get("ok"):
            _proc_mod.kickstart_gateway()
        return {"content": [{"type": "text", "text": json.dumps(res, indent=2)}], "structuredContent": res}

    return {"isError": True, "content": [{"type": "text", "text": f"Unknown tool: {name}"}]}


def handle_rpc(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

    if method == "notifications/initialized" or req_id is None and str(method).startswith("notifications/"):
        return None

    def ok(result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def err(code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    if method == "initialize":
        client_ver = params.get("protocolVersion") or PROTOCOL_VERSION
        return ok({
            "protocolVersion": client_ver,
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": "antigravity-model-hub", "version": __version__},
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": list_tools()})
    if method == "tools/call":
        name = str(params.get("name") or "")
        arguments = params.get("arguments")
        return ok(call_tool(name, arguments if isinstance(arguments, dict) else {}))
    if method == "resources/list":
        return ok({"resources": list_resources()})
    if method == "resources/read":
        uri = str(params.get("uri") or "")
        if uri != APP_URI:
            return err(-32602, f"Unknown resource URI: {uri}")
        return ok({
            "contents": [
                {
                    "uri": APP_URI,
                    "mimeType": APP_MIME,
                    "text": _dashboard_html(),
                    "_meta": {"ui": {"prefersBorder": False}},
                }
            ]
        })
    return err(-32601, f"Method not found: {method}")


def _read_message() -> dict[str, Any] | None:
    """Read either newline-delimited JSON-RPC or Content-Length framed JSON-RPC from stdin."""
    first = sys.stdin.buffer.readline()
    if not first:
        return None
    stripped = first.strip()
    if not stripped:
        return {}
    if stripped.startswith(b"{"):
        return json.loads(stripped.decode("utf-8"))
    headers: dict[str, str] = {}
    line = first
    while line and line.strip():
        if b":" in line:
            k, v = line.decode("ascii", errors="ignore").split(":", 1)
            headers[k.strip().lower()] = v.strip()
        line = sys.stdin.buffer.readline()
    length = int(headers.get("content-length", "0"))
    if length <= 0:
        return None
    body = sys.stdin.buffer.read(length)
    return json.loads(body.decode("utf-8"))


def _write_message(payload: dict[str, Any]) -> None:
    out = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
    sys.stdout.buffer.write(out)
    sys.stdout.buffer.flush()


def main() -> int:
    while True:
        try:
            msg = _read_message()
        except Exception:
            break
        if msg is None:
            break
        if not msg:
            continue
        resp = handle_rpc(msg)
        if resp is not None:
            _write_message(resp)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
