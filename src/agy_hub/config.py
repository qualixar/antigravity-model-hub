"""Cross-platform paths, secret-free config readers, and safe settings backups."""

from __future__ import annotations

import json
import os
import platform
import shutil
import time
from pathlib import Path
from typing import Any

DEFAULT_CTX = 200_000
LOOPBACK_HOST = "127.0.0.1"
DEFAULT_PORTS = {
    "gateway": 24180,
    "omniroute": 20128,
    "freellmapi": 3001,
}
OPTIONAL_OLLAMA_PORT = 11434


def hub_dir() -> Path:
    env = os.environ.get("AGY_HUB_DIR", "").strip()
    if env:
        return Path(env).expanduser()
    if platform.system() == "Windows":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "agy-hub"
    return Path.home() / ".local" / "share" / "agy-hub"


def backups_dir() -> Path:
    return hub_dir() / "backups"


def windows_cache_path() -> Path:
    return hub_dir() / "model_windows.json"


def last_refresh_path() -> Path:
    return hub_dir() / "last_refresh"


def agents_dir() -> Path:
    return hub_dir() / "agents"


def pids_dir() -> Path:
    return hub_dir() / "pids"


def enabled_providers_state_path() -> Path:
    return hub_dir() / "enabled_providers.json"


def byom_config_path() -> Path:
    env = os.environ.get("AGY_BYOM_CONFIG", "").strip()
    if env:
        return Path(env).expanduser()
    sysname = platform.system()
    if sysname == "Darwin":
        mac = Path.home() / "Library" / "Application Support" / "agy-byom" / "config.json"
        if mac.exists():
            return mac
    elif sysname == "Windows":
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        win = Path(appdata) / "agy-byom" / "config.json"
        if win.exists():
            return win
    return Path.home() / ".config" / "agy-byom" / "config.json"


def antigravity_settings_paths() -> list[Path]:
    home = Path.home()
    return [
        home / ".gemini" / "antigravity" / "settings.json",
        home / ".gemini" / "antigravity-ide" / "settings.json",
        home / ".gemini" / "antigravity-cli" / "settings.json",
    ]


def hub_env_paths() -> list[Path]:
    """Candidate env files read privately (never echoed)."""
    home = Path.home()
    paths = []
    override = os.environ.get("AGY_HUB_ENV_FILE", "").strip()
    if override:
        paths.append(Path(override).expanduser())
    paths.extend([
        home / ".antigravity-hub.env",
        home / ".local" / "share" / "freellmapi" / ".unified-key.env",
    ])
    return paths


def load_env_privately(extra_paths: list[Path] | None = None) -> dict[str, str]:
    """Load KEY=VALUE pairs from private env files without printing or logging values."""
    out: dict[str, str] = {}
    candidates = list(extra_paths) if extra_paths is not None else hub_env_paths()
    # Later files do not overwrite earlier higher-precedence files
    for p in reversed(candidates):
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            continue
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].strip()
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and v:
                out[k] = v
    return out


def backup_file(path: Path) -> Path | None:
    if not path.is_file():
        return None
    bdir = backups_dir()
    bdir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    dest = bdir / f"{path.name}.bak.{ts}"
    shutil.copy2(path, dest)
    if platform.system() != "Windows":
        try:
            os.chmod(dest, 0o600)
        except OSError:
            pass
    return dest


def has_enabled_byom_providers(cfg_path: Path | None = None) -> bool:
    """True when agy-byom config has at least one enabled provider with an enabled model."""
    target = cfg_path or byom_config_path()
    if not target.is_file():
        return False
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return False
    for prov in data.get("providers", []):
        if not isinstance(prov, dict) or prov.get("enabled") is False:
            continue
        for m in prov.get("models", []):
            if isinstance(m, dict) and m.get("enabled") is not False:
                return True
    return False


def set_byom_providers_enabled(
    enabled: bool,
    *,
    cfg_path: Path | None = None,
    state_path: Path | None = None,
) -> list[str]:
    """Enable or disable router providers in agy-byom config for zero-restart hot toggling."""
    target = cfg_path or byom_config_path()
    if not target.is_file():
        return []
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return []

    st_file = state_path or enabled_providers_state_path()
    providers = [p for p in data.get("providers", []) if isinstance(p, dict)]
    changed: list[str] = []

    if not enabled:
        currently_on = [str(p.get("id")) for p in providers if p.get("enabled") is not False and p.get("id")]
        if currently_on:
            st_file.parent.mkdir(parents=True, exist_ok=True)
            st_file.write_text(json.dumps({"providers": currently_on}, indent=2) + "\n", encoding="utf-8")
        for p in providers:
            if p.get("enabled") is not False:
                p["enabled"] = False
                changed.append(str(p.get("id") or ""))
    else:
        restore_ids: set[str] = set()
        if st_file.is_file():
            try:
                saved = json.loads(st_file.read_text(encoding="utf-8")).get("providers", [])
                if isinstance(saved, list):
                    restore_ids = {str(x) for x in saved if x}
            except Exception:
                pass
        if not restore_ids:
            restore_ids = {str(p.get("id")) for p in providers if p.get("id") and p.get("models")}
        for p in providers:
            pid = str(p.get("id") or "")
            if pid in restore_ids and p.get("enabled") is False:
                p["enabled"] = True
                changed.append(pid)

    if changed:
        backup_file(target)
        target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        chmod_owner_only(target)
    return changed


def is_hub_synced(settings_path: Path | None = None, cfg_path: Path | None = None) -> bool:
    """True when Hub routes are active (either synced in settings.json or enabled on active gateway)."""
    target = settings_path or (Path.home() / ".gemini" / "antigravity" / "settings.json")
    settings_has_models = False
    try:
        raw = target.read_text(encoding="utf-8", errors="ignore")
        settings_has_models = ("customModelsConfig" in raw) or ("127.0.0.1:24180" in raw)
    except OSError:
        pass
    if not settings_has_models:
        return False
    # If agy-byom config exists and all providers were explicitly hot-disabled, Hub is OFF
    cfg = cfg_path or byom_config_path()
    if cfg.is_file():
        return has_enabled_byom_providers(cfg)
    return True


def read_models_redacted(cfg_path: Path | None = None, *, include_disabled_providers: bool = True) -> list[dict[str, Any]]:
    """Return ONLY non-secret model metadata from agy-byom config (never API keys/headers/URLs)."""
    target = cfg_path or byom_config_path()
    if not target.is_file():
        return []
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except Exception:
        return []
    rows: list[dict[str, Any]] = []
    for prov in data.get("providers", []):
        if not isinstance(prov, dict):
            continue
        if not include_disabled_providers and prov.get("enabled") is False:
            continue
        pid = str(prov.get("id") or "")
        for m in prov.get("models", []):
            if not isinstance(m, dict):
                continue
            if m.get("enabled") is False:
                continue
            raw_inputs = m.get("inputs")
            inputs = (
                [str(x).lower() for x in raw_inputs if isinstance(x, str) and x.strip()]
                if isinstance(raw_inputs, list) and raw_inputs
                else ["text"]
            )
            rows.append({
                "provider": pid,
                "id": str(m.get("id") or ""),
                "name": str(m.get("name") or m.get("id") or ""),
                "alias": str(m.get("alias") or ""),
                "contextWindow": int(m.get("contextWindow") or DEFAULT_CTX),
                "maxOutput": m.get("maxOutput"),
                "inputs": inputs,
            })
    return rows


def chmod_owner_only(path: Path) -> None:
    if platform.system() != "Windows":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
