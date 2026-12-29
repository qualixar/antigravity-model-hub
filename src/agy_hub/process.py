"""Cross-platform loopback service lifecycle, RAM inspection, and live-session protection."""

from __future__ import annotations

import os
import platform
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

from .config import DEFAULT_PORTS, LOOPBACK_HOST, agents_dir, hub_dir, is_hub_synced, last_refresh_path


def is_port_listening(port: int, host: str = LOOPBACK_HOST, timeout: float = 0.25) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        return sock.connect_ex((host, port)) == 0
    except OSError:
        return False
    finally:
        try:
            sock.close()
        except OSError:
            pass


def _port_pid_and_ram_mb(port: int) -> tuple[int | None, int | None]:
    sysname = platform.system()
    if sysname in ("Darwin", "Linux"):
        lsof = shutil.which("lsof")
        if lsof:
            try:
                r = subprocess.run(
                    [lsof, "-tiTCP:" + str(port), "-sTCP:LISTEN"],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    check=False,
                )
                first = (r.stdout or "").strip().splitlines()
                if first and first[0].isdigit():
                    pid = int(first[0])
                    ps = subprocess.run(
                        ["ps", "-o", "rss=", "-p", str(pid)],
                        capture_output=True,
                        text=True,
                        timeout=3,
                        check=False,
                    )
                    rss_s = (ps.stdout or "").strip()
                    ram_mb = int(rss_s) // 1024 if rss_s.isdigit() else None
                    return pid, ram_mb
            except Exception:
                pass
    elif sysname == "Windows":
        try:
            r = subprocess.run(
                ["netstat", "-ano", "-p", "TCP"],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            needle = f":{port}"
            for line in (r.stdout or "").splitlines():
                if needle in line and "LISTENING" in line.upper():
                    parts = line.split()
                    if parts and parts[-1].isdigit():
                        return int(parts[-1]), None
        except Exception:
            pass
    return None, None


def is_app_routed_via_gateway() -> bool:
    """True if a running Antigravity instance is currently connected/routed via 127.0.0.1:24180."""
    sysname = platform.system()
    if os.environ.get("CLOUD_CODE_URL") == "http://127.0.0.1:24180":
        if sysname in ("Darwin", "Linux"):
            r = subprocess.run(["pgrep", "-f", "Antigravity"], capture_output=True, check=False)
            if r.returncode == 0:
                return True
        else:
            return True

    if sysname == "Darwin":
        try:
            pids = subprocess.run(
                ["pgrep", "-f", "language_server"], capture_output=True, text=True, timeout=3, check=False
            )
            for pid in (pids.stdout or "").split():
                if not pid.isdigit():
                    continue
                env_out = subprocess.run(
                    ["ps", "eww", "-p", pid], capture_output=True, text=True, timeout=3, check=False
                )
                if "CLOUD_CODE_URL=http://127.0.0.1:24180" in (env_out.stdout or ""):
                    return True
        except Exception:
            pass

    lsof = shutil.which("lsof")
    if lsof and sysname in ("Darwin", "Linux"):
        try:
            est = subprocess.run(
                [lsof, "-nP", "-iTCP:24180", "-sTCP:ESTABLISHED"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            for line in (est.stdout or "").splitlines()[1:]:
                if "agy-byom" not in line:
                    return True
        except Exception:
            pass
    return False


def boot_autostart_leaks() -> list[str]:
    """Return any router startup entries that would auto-start at OS boot."""
    leaks: list[str] = []
    sysname = platform.system()
    needles = ("agy.byom", "freellmapi", "omniroute")
    if sysname == "Darwin":
        la = Path.home() / "Library" / "LaunchAgents"
        if la.is_dir():
            for entry in la.iterdir():
                if any(n in entry.name.lower() for n in needles):
                    leaks.append(str(entry))
    elif sysname == "Linux":
        sd = Path.home() / ".config" / "systemd" / "user" / "default.target.wants"
        if sd.is_dir():
            for entry in sd.iterdir():
                if any(n in entry.name.lower() for n in needles):
                    leaks.append(str(entry))
    return leaks


def get_status() -> dict[str, Any]:
    services: dict[str, dict[str, Any]] = {}
    total_ram_mb = 0
    for name, port in DEFAULT_PORTS.items():
        up = is_port_listening(port)
        pid, ram_mb = _port_pid_and_ram_mb(port) if up else (None, None)
        if ram_mb:
            total_ram_mb += ram_mb
        services[name] = {"port": port, "up": up, "pid": pid, "ramMb": ram_mb}

    stamp = last_refresh_path()
    last_refresh_days: int | None = None
    last_refresh_iso: str | None = None
    if stamp.is_file():
        try:
            age_s = max(0, int(time.time() - stamp.stat().st_mtime))
            last_refresh_days = age_s // 86400
            last_refresh_iso = stamp.read_text(encoding="utf-8").strip() or None
        except OSError:
            pass

    leaks = boot_autostart_leaks()
    synced = is_hub_synced()
    routed = is_app_routed_via_gateway()
    return {
        "mode": "HUB" if synced else "DEFAULT",
        "settingsSynced": synced,
        "runningAppRouted": routed,
        "restartRequired": synced != routed,
        "services": services,
        "totalRamMb": total_ram_mb,
        "lastRefreshDays": last_refresh_days,
        "lastRefreshAt": last_refresh_iso,
        "bootAutostartClean": len(leaks) == 0,
        "bootAutostartLeaks": leaks,
    }


def start_servers(wait_seconds: int = 18) -> dict[str, Any]:
    """Start local loopback services on demand (never registers OS boot autostart)."""
    sysname = platform.system()
    ag_dir = agents_dir()
    started_labels: list[str] = []

    if sysname == "Darwin" and ag_dir.is_dir():
        uid_s = str(os.getuid())
        for plist in sorted(ag_dir.glob("*.plist")):
            label = plist.stem
            r = subprocess.run(
                ["launchctl", "bootstrap", f"gui/{uid_s}", str(plist)],
                capture_output=True,
                text=True,
                check=False,
            )
            if r.returncode != 0:
                subprocess.run(
                    ["launchctl", "kickstart", f"gui/{uid_s}/{label}"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
            started_labels.append(label)
    else:
        script = hub_dir() / ("start-services.cmd" if sysname == "Windows" else "start-services.sh")
        if script.is_file():
            cmd = [str(script)] if sysname == "Windows" else ["/bin/sh", str(script)]
            subprocess.run(cmd, capture_output=True, text=True, check=False)
            started_labels.append(script.name)
        else:
            agy_byom = shutil.which("agy-byom")
            if agy_byom and not is_port_listening(DEFAULT_PORTS["gateway"]):
                subprocess.Popen(
                    [agy_byom, "serve"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=(sysname != "Windows"),
                )
                started_labels.append("agy-byom")

    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        if is_port_listening(DEFAULT_PORTS["gateway"]):
            break
        time.sleep(0.5)

    return {
        "started": started_labels,
        "ports": {name: is_port_listening(p) for name, p in DEFAULT_PORTS.items()},
    }


def kickstart_gateway() -> bool:
    sysname = platform.system()
    if sysname == "Darwin":
        uid_s = str(os.getuid())
        subprocess.run(
            ["launchctl", "kickstart", "-k", f"gui/{uid_s}/io.agy.byom"],
            capture_output=True,
            check=False,
        )
        for _ in range(20):
            if is_port_listening(DEFAULT_PORTS["gateway"]):
                return True
            time.sleep(0.4)
    return is_port_listening(DEFAULT_PORTS["gateway"])


def stop_servers(force: bool = False) -> dict[str, Any]:
    if not force and is_app_routed_via_gateway():
        return {
            "ok": False,
            "refused": True,
            "reason": "Running Antigravity is still routed via 127.0.0.1:24180. Quit and reopen Antigravity first.",
        }

    sysname = platform.system()
    ag_dir = agents_dir()
    if sysname == "Darwin" and ag_dir.is_dir():
        uid_s = str(os.getuid())
        for plist in sorted(ag_dir.glob("*.plist")):
            subprocess.run(
                ["launchctl", "bootout", f"gui/{uid_s}/{plist.stem}"],
                capture_output=True,
                check=False,
            )
    else:
        script = hub_dir() / ("stop-services.cmd" if sysname == "Windows" else "stop-services.sh")
        if script.is_file():
            cmd = [str(script)] if sysname == "Windows" else ["/bin/sh", str(script)]
            subprocess.run(cmd, capture_output=True, check=False)

    time.sleep(1.0)
    return {
        "ok": True,
        "refused": False,
        "ports": {name: is_port_listening(p) for name, p in DEFAULT_PORTS.items()},
    }
