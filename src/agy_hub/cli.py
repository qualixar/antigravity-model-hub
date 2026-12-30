"""Cross-platform CLI entrypoint for Qualixar Antigravity Model Hub."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from typing import Any

from . import REPO_URL, __version__
from .config import (
    DEFAULT_PORTS,
    antigravity_settings_paths,
    backup_file,
    last_refresh_path,
    read_models_redacted,
    set_byom_providers_enabled,
)
from .discovery import refresh_models, sync_windows_only
from .doctor import run_doctor
from .process import (
    get_status,
    is_app_routed_via_gateway,
    is_port_listening,
    kickstart_gateway,
    start_servers,
    stop_servers,
)


def _run_agy_byom(args: list[str]) -> tuple[int, str]:
    exe = shutil.which("agy-byom")
    if not exe:
        return 127, "agy-byom binary not found on PATH"
    proc = subprocess.run([exe, *args], capture_output=True, text=True, check=False)
    out = (proc.stdout or proc.stderr or "").strip()
    return proc.returncode, out


def cmd_on(*, skip_refresh: bool = False) -> dict[str, Any]:
    for sp in antigravity_settings_paths():
        backup_file(sp)
    start_res = start_servers()
    if not is_port_listening(DEFAULT_PORTS["gateway"]):
        return {
            "ok": False,
            "error": "Gateway 127.0.0.1:24180 is not listening; aborting before modifying Antigravity.",
            "start": start_res,
        }

    set_byom_providers_enabled(True)
    refreshed = None
    stamp = last_refresh_path()
    stale = (not stamp.is_file()) or ((time.time() - stamp.stat().st_mtime) > 259_200)
    if not skip_refresh and stale:
        refreshed = refresh_models()
    else:
        refreshed = sync_windows_only()

    kickstart_gateway()
    rc, sync_out = _run_agy_byom(["sync-antigravity"])
    routed = is_app_routed_via_gateway()
    return {
        "ok": rc == 0,
        "mode": "HUB",
        "restartRequired": not routed,
        "refresh": refreshed,
        "syncOutput": "\n".join(sync_out.splitlines()[:4]),
        "message": (
            "HUB ON (live — zero restart needed). Open or refresh the model picker to use all verified routes."
            if routed
            else "HUB ON. Reopen Antigravity once to attach this window to 127.0.0.1:24180 (after that, Hub On/Off toggles live without restarting)."
        ),
    }


def cmd_off() -> dict[str, Any]:
    for sp in antigravity_settings_paths():
        backup_file(sp)
    routed = is_app_routed_via_gateway()
    disabled_providers = set_byom_providers_enabled(False)
    stop_res = stop_servers(force=False)

    if routed:
        # Keep the lightweight :24180 passthrough + desktop hook intact so live chats never break
        # AND turning Hub back ON later takes zero Antigravity restart.
        kickstart_gateway()
        return {
            "ok": True,
            "mode": "DEFAULT",
            "disabledProviders": disabled_providers,
            "serversStopped": False,
            "backendsStopped": True,
            "restartRequired": False,
            "ports": stop_res.get("ports", {}),
            "message": (
                "HUB OFF (live — zero restart needed). OmniRoute & FreeLLMAPI stopped; "
                "all router models disabled on :24180 while keeping native models active."
            ),
        }

    rc, rm_out = _run_agy_byom(["sync-antigravity", "--remove"])
    return {
        "ok": rc == 0 and bool(stop_res.get("ok", True)),
        "mode": "DEFAULT",
        "disabledProviders": disabled_providers,
        "serversStopped": True,
        "backendsStopped": True,
        "restartRequired": False,
        "ports": stop_res.get("ports", {}),
        "syncOutput": "\n".join(rm_out.splitlines()[:3]),
        "message": "HUB OFF. All loopback servers stopped (0 MB hub RAM).",
    }


def _print_status_human(st: dict[str, Any]) -> None:
    label = "HUB ON" if st["mode"] == "HUB" else "HUB OFF"
    print(f"Qualixar Antigravity Model Hub v{__version__}  ({REPO_URL})")
    print(f"Mode:         {label} ({'router models active' if st['mode'] == 'HUB' else 'native Antigravity only'})")
    print(f"Running app:  {'ATTACHED to 127.0.0.1:24180 (zero-restart hot toggle ready)' if st['runningAppRouted'] else 'direct to Google'}")
    for name, info in st["services"].items():
        if info["up"]:
            ram = f"{info['ramMb']} MB" if info["ramMb"] is not None else "n/a"
            print(f"  127.0.0.1:{info['port']} ({name:<10}) UP    pid={info['pid']}  ram={ram}")
        else:
            print(f"  127.0.0.1:{info['port']} ({name:<10}) DOWN")
    days = st.get("lastRefreshDays")
    print(f"Last tested:  {'never' if days is None else f'{days} days ago (auto re-tests on `on` after 3 days)'}")
    print(f"Boot startup: {'none (0 MB on reboot)' if st['bootAutostartClean'] else 'WARNING: router autostart detected'}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="agy-hub", description="Qualixar Antigravity Model Hub CLI")
    p.add_argument("--version", action="version", version=f"agy-hub {__version__}")
    sub = p.add_subparsers(dest="cmd")

    for name in ("status", "on", "off", "stop", "doctor", "models"):
        sp = sub.add_parser(name)
        sp.add_argument("--json", action="store_true", dest="as_json")
        if name == "on":
            sp.add_argument("--skip-refresh", action="store_true")
        if name == "doctor":
            sp.add_argument("--vision", action="store_true", help="Also run a live PNG vision probe against the gateway")

    sp_ref = sub.add_parser("refresh")
    sp_ref.add_argument("--windows-only", action="store_true")
    sp_ref.add_argument("--cap", type=int, default=None)
    sp_ref.add_argument("--json", action="store_true", dest="as_json")

    args = p.parse_args(argv)
    cmd = args.cmd or "status"
    as_json = bool(getattr(args, "as_json", False))

    if cmd == "status":
        res = get_status()
        if as_json:
            print(json.dumps(res, indent=2))
        else:
            _print_status_human(res)
        return 0
    if cmd == "on":
        res = cmd_on(skip_refresh=bool(getattr(args, "skip_refresh", False)))
        print(json.dumps(res, indent=2) if as_json else res.get("message") or res.get("error", ""))
        return 0 if res.get("ok") else 1
    if cmd == "off":
        res = cmd_off()
        print(json.dumps(res, indent=2) if as_json else res.get("message", ""))
        return 0 if res.get("ok") else 1
    if cmd == "stop":
        res = stop_servers(force=False)
        print(json.dumps(res, indent=2) if as_json else (res.get("reason") or "Stopped local loopback services."))
        return 0 if res.get("ok") else 1
    if cmd == "refresh":
        res = sync_windows_only() if args.windows_only else refresh_models(cap=args.cap)
        if res.get("ok"):
            kickstart_gateway()
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1
    if cmd == "doctor":
        res = run_doctor(probe_vision_live=bool(getattr(args, "vision", False)))
        if as_json:
            print(json.dumps(res, indent=2))
        else:
            print(f"Doctor overall: {res['overall']}")
            for c in res["checks"]:
                print(f"  [{c['status']:<4}] {c['id']}: {c['detail']}")
        return 0 if res["overall"] != "FAIL" else 1
    if cmd == "models":
        rows = read_models_redacted()
        if as_json:
            print(json.dumps({"models": rows}, indent=2))
        else:
            for r in rows:
                mods = ",".join(r.get("inputs") or ["text"])
                print(f"  {r['name']:<44} ctx={r['contextWindow']:>9,}  [{mods}] ({r['provider']})")
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
