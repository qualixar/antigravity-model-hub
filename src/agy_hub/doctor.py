"""Read-only security and reliability doctor for Qualixar Antigravity Model Hub."""

from __future__ import annotations

import os
import platform
import re
import shutil
import stat
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from . import MIN_AGY_BYOM_VERSION
from .config import DEFAULT_PORTS, byom_config_path, windows_cache_path
from .process import boot_autostart_leaks, get_status, is_port_listening

_SEMVER_RE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")


def parse_semver(text: str) -> tuple[int, int, int] | None:
    m = _SEMVER_RE.search(text or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def detect_agy_byom_version(binary: str | None = None) -> str | None:
    exe = binary or shutil.which("agy-byom")
    if not exe:
        candidate = Path.home() / ".local" / "bin" / "agy-byom"
        if candidate.is_file():
            exe = str(candidate)
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=4, check=False)
        return (r.stdout or r.stderr or "").strip() or None
    except Exception:
        return None


def _check_file_mode_0600(path: Path) -> tuple[bool, str]:
    if not path.is_file():
        return True, "not present"
    if platform.system() == "Windows":
        return True, "Windows ACL (manual review)"
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        return False, f"mode {oct(mode)} is too open (run: chmod 600 {path})"
    return True, f"mode {oct(mode)} (owner-only)"


def _check_omniroute_401() -> tuple[str, str]:
    if not is_port_listening(DEFAULT_PORTS["omniroute"]):
        return "SKIP", "OmniRoute :20128 is stopped"
    req = urllib.request.Request(f"http://127.0.0.1:{DEFAULT_PORTS['omniroute']}/v1/models")
    try:
        with urllib.request.urlopen(req, timeout=3) as r:
            return "FAIL", f"Unauthenticated /v1/models returned HTTP {r.status} (set REQUIRE_API_KEY=true)"
    except urllib.error.HTTPError as e:
        code = e.code
        e.close()
        if code in (401, 403):
            return "PASS", f"Unauthenticated /v1/models blocked with HTTP {code}"
        return "WARN", f"Unauthenticated /v1/models returned HTTP {code}"
    except Exception as exc:
        return "WARN", f"Could not probe OmniRoute :20128 ({type(exc).__name__})"


def run_doctor(
    *,
    byom_version_str: str | None = None,
    cfg_path: Path | None = None,
) -> dict[str, Any]:
    """Run read-only security, version, loopback, permission, and cache checks (never prints secrets)."""
    checks: list[dict[str, str]] = []

    # 1. agy-byom version >= 1.6.0 (prevents 32 MiB passthrough truncation HTTP 400 bug)
    ver_raw = byom_version_str if byom_version_str is not None else detect_agy_byom_version()
    parsed = parse_semver(ver_raw or "")
    if parsed is None:
        checks.append({
            "id": "agy_byom_version",
            "status": "WARN",
            "detail": "agy-byom binary not found on PATH (required for Hub mode).",
        })
    elif parsed < MIN_AGY_BYOM_VERSION:
        min_s = ".".join(str(x) for x in MIN_AGY_BYOM_VERSION)
        checks.append({
            "id": "agy_byom_version",
            "status": "FAIL",
            "detail": f"Found {ver_raw}; upgrade to v{min_s}+ (agy-byom update --yes) to prevent 32 MiB JSON truncation HTTP 400 on large chats.",
        })
    else:
        checks.append({
            "id": "agy_byom_version",
            "status": "PASS",
            "detail": f"{ver_raw} (>= v1.6.0 large-request streaming fix active)",
        })

    # 2. Boot autostart cleanliness
    leaks = boot_autostart_leaks()
    if leaks:
        checks.append({
            "id": "boot_autostart",
            "status": "WARN",
            "detail": f"Router startup items found in OS boot folder ({len(leaks)}): move to ~/.local/share/agy-hub/agents/ for 0 MB boot RAM.",
        })
    else:
        checks.append({
            "id": "boot_autostart",
            "status": "PASS",
            "detail": "Zero router daemons registered for OS boot (0 MB idle RAM on reboot).",
        })

    # 3. File permissions on agy-byom config & private env
    cfg = cfg_path or byom_config_path()
    ok_cfg, msg_cfg = _check_file_mode_0600(cfg)
    checks.append({
        "id": "byom_config_perms",
        "status": "PASS" if ok_cfg else "FAIL",
        "detail": f"agy-byom config: {msg_cfg}",
    })

    env_file = Path.home() / ".antigravity-hub.env"
    ok_env, msg_env = _check_file_mode_0600(env_file)
    checks.append({
        "id": "hub_env_perms",
        "status": "PASS" if ok_env else "FAIL",
        "detail": f"~/.antigravity-hub.env: {msg_env}",
    })

    # 4. OmniRoute unauthenticated 401 lock
    omni_status, omni_msg = _check_omniroute_401()
    checks.append({"id": "omniroute_auth_lock", "status": omni_status, "detail": omni_msg})

    # 5. Real contextWindow cache
    wc = windows_cache_path()
    if wc.is_file():
        checks.append({
            "id": "model_windows_cache",
            "status": "PASS",
            "detail": f"Real context-window cache ready ({wc})",
        })
    else:
        checks.append({
            "id": "model_windows_cache",
            "status": "WARN",
            "detail": "model_windows.json missing; run `agy-hub refresh --windows-only` to populate real model windows.",
        })

    overall = "PASS"
    if any(c["status"] == "FAIL" for c in checks):
        overall = "FAIL"
    elif any(c["status"] == "WARN" for c in checks):
        overall = "WARN"

    return {
        "overall": overall,
        "status": get_status(),
        "checks": checks,
    }
