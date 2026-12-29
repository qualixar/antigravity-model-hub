"""Live router discovery, real contextWindow extraction, tool-call verification, and secret-free cache."""

from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .config import (
    DEFAULT_CTX,
    backup_file,
    byom_config_path,
    chmod_owner_only,
    last_refresh_path,
    load_env_privately,
    windows_cache_path,
)

SKIP_RE = re.compile(
    r"embed|whisper|tts|image|vision-only|rerank|guard|moderation|audio|video|transcri|^claude-|^gpt-4|fusion",
    re.I,
)
PREFIX_MAP = {
    "openrouter": "OR",
    "omniroute": "Omni",
    "freellmapi": "Free",
    "ollama": "Local",
}
LIMIT_MAP = {
    "openrouter": 40,
    "omniroute": 40,
    "freellmapi": 45,
}
ROUTER_ENDPOINTS = (
    ("openrouter", "https://openrouter.ai/api/v1/models", "OPENROUTER_API_KEY"),
    ("omniroute", "http://127.0.0.1:20128/v1/models", "OMNIROUTE_API_KEY"),
    ("freellmapi", "http://127.0.0.1:3001/v1/models", "FREELLMAPI_API_KEY"),
)


def extract_limits(model_obj: Any) -> tuple[int | None, int | None]:
    """Extract (contextWindow, maxOutput) integers from a router /v1/models entry."""
    if not isinstance(model_obj, dict):
        return None, None
    top = model_obj.get("top_provider") if isinstance(model_obj.get("top_provider"), dict) else {}
    ctx: int | None = None
    for val in (
        model_obj.get("context_length"),
        model_obj.get("contextWindow"),
        model_obj.get("context_window"),
        model_obj.get("max_context_window"),
        model_obj.get("max_input_tokens"),
        top.get("context_length"),
    ):
        try:
            iv = int(val)
            if iv >= 4096:
                ctx = iv
                break
        except (TypeError, ValueError):
            continue

    mout: int | None = None
    for val in (
        model_obj.get("max_output_tokens"),
        model_obj.get("maxOutput"),
        model_obj.get("max_completion_tokens"),
        top.get("max_completion_tokens"),
    ):
        try:
            iv = int(val)
            if iv >= 1024:
                mout = iv
                break
        except (TypeError, ValueError):
            continue
    if ctx and mout and mout >= ctx:
        mout = max(4096, ctx // 4)
    return ctx, mout


def pretty_model_name(mid: str) -> str:
    base = mid.split("/")[-1].replace(":free", "")
    return re.sub(r"[-_]+", " ", base).strip()


def write_windows_cache(cfg_dict: dict[str, Any], target: Path | None = None) -> Path:
    """Write a secret-free mapping of model identifiers -> real contextWindow for hooks & UI."""
    cache_file = target or windows_cache_path()
    models_map: dict[str, dict[str, Any]] = {}
    for prov in cfg_dict.get("providers", []):
        if not isinstance(prov, dict):
            continue
        pid = str(prov.get("id") or "")
        for m in prov.get("models", []):
            if not isinstance(m, dict):
                continue
            mid = str(m.get("id") or "").strip()
            alias = str(m.get("alias") or "").strip()
            name = str(m.get("name") or "").strip()
            try:
                ctx_i = int(m.get("contextWindow") or DEFAULT_CTX)
            except (TypeError, ValueError):
                ctx_i = DEFAULT_CTX
            entry = {
                "contextWindow": ctx_i,
                "maxOutput": m.get("maxOutput"),
                "provider": pid,
                "id": mid,
                "name": name,
            }
            slug = re.sub(r"[^a-z0-9.:-]+", "-", mid.lower()).strip("-")
            for key in (
                mid,
                alias,
                name,
                f"byom/{mid}",
                f"byom/{alias}" if alias else "",
                f"byom/{mid.replace('/', '-')}",
                f"byom/{slug}" if slug else "",
            ):
                if key:
                    models_map[key.lower()] = entry

    cache_file.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache_file.with_name(f"{cache_file.name}.tmp.{os.getpid()}")
    tmp.write_text(
        json.dumps({"updatedAt": time.strftime("%Y-%m-%dT%H:%M:%S"), "models": models_map}, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp, cache_file)
    try:
        os.chmod(cache_file, 0o644)
    except OSError:
        pass
    return cache_file


def _fetch_models_http(url: str, key: str, timeout: int = 20) -> list[dict[str, Any]]:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.load(resp).get("data", [])
        return data if isinstance(data, list) else []


def fetch_router_catalogs(
    env_map: dict[str, str] | None = None,
    fetcher=_fetch_models_http,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, dict[str, tuple[int | None, int | None]]], dict[str, str]]:
    env = env_map if env_map is not None else load_env_privately()
    catalogs: dict[str, list[dict[str, Any]]] = {}
    limits: dict[str, dict[str, tuple[int | None, int | None]]] = {}
    errors: dict[str, str] = {}
    for pid, url, key_name in ROUTER_ENDPOINTS:
        try:
            key = env.get(key_name) or os.environ.get(key_name, "")
            items = fetcher(url, key)
            catalogs[pid] = items
            limits[pid] = {
                str(m.get("id")): extract_limits(m)
                for m in items
                if isinstance(m, dict) and m.get("id")
            }
        except Exception as exc:
            catalogs[pid] = []
            limits[pid] = {}
            errors[pid] = type(exc).__name__
    return catalogs, limits, errors


def _default_tool_probe(provider_id: str, model_id: str) -> tuple[bool, Any, int | None]:
    try:
        proc = subprocess.run(
            ["agy-byom", "test-tools", "--provider", provider_id, "--model", model_id, "--json"],
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
        )
        parsed = json.loads(proc.stdout or "{}")
        return bool(parsed.get("ok")), parsed.get("statusCode"), parsed.get("latencyMs")
    except Exception:
        return False, "timeout", None


def sync_windows_only(
    cfg_path: Path | None = None,
    cache_target: Path | None = None,
    fetcher=_fetch_models_http,
) -> dict[str, Any]:
    target = cfg_path or byom_config_path()
    if not target.is_file():
        return {"ok": False, "error": f"agy-byom config not found at {target}"}
    _, limits, errors = fetch_router_catalogs(fetcher=fetcher)
    backup_file(target)
    data = json.loads(target.read_text(encoding="utf-8"))
    updated = 0
    for prov in data.get("providers", []):
        if not isinstance(prov, dict):
            continue
        plim = limits.get(str(prov.get("id") or ""), {})
        for m in prov.get("models", []):
            if not isinstance(m, dict):
                continue
            ctx, mout = plim.get(str(m.get("id") or ""), (None, None))
            if ctx:
                m["contextWindow"] = ctx
                updated += 1
            if mout:
                m["maxOutput"] = mout
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    chmod_owner_only(target)
    cache_out = write_windows_cache(data, target=cache_target)
    return {
        "ok": True,
        "updated": updated,
        "cachePath": str(cache_out),
        "routerErrors": errors,
    }


def refresh_models(
    *,
    cap: int | None = None,
    cfg_path: Path | None = None,
    cache_target: Path | None = None,
    fetcher=_fetch_models_http,
    probe=_default_tool_probe,
) -> dict[str, Any]:
    """Discover free models, tool-call test every candidate, keep only PASS, capture real windows."""
    target = cfg_path or byom_config_path()
    if not target.is_file():
        return {"ok": False, "error": f"agy-byom config not found at {target}"}

    max_per_router = cap if cap is not None else int(os.environ.get("HUB_CAP", "15"))
    catalogs, limits, router_errors = fetch_router_catalogs(fetcher=fetcher)
    backup = backup_file(target)
    data = json.loads(target.read_text(encoding="utf-8"))
    prov_map = {str(p.get("id")): p for p in data.get("providers", []) if isinstance(p, dict)}

    cands: dict[str, list[str]] = {"openrouter": [], "omniroute": [], "freellmapi": []}
    for m in catalogs.get("openrouter", []):
        mid = str(m.get("id") or "")
        if (mid.endswith(":free") or mid == "openrouter/free") and "tools" in (
            m.get("supported_parameters") or ["tools"]
        ) and not mid.startswith("~"):
            cands["openrouter"].append(mid)
    for m in catalogs.get("omniroute", []):
        mid = str(m.get("id") or "")
        if mid.endswith(":free") and not SKIP_RE.search(mid) and ":tee" not in mid:
            cands["omniroute"].append(mid)
    for m in catalogs.get("freellmapi", []):
        mid = str(m.get("id") or "")
        if mid and not SKIP_RE.search(mid):
            cands["freellmapi"].append(mid)

    for pid in cands:
        cands[pid] = list(dict.fromkeys(cands[pid]))[: LIMIT_MAP[pid]]

    def _build_entry(pid: str, mid: str) -> dict[str, Any]:
        existing = prov_map[pid].get("models") or []
        base = copy.deepcopy(existing[0]) if existing and isinstance(existing[0], dict) else {}
        prefix = PREFIX_MAP.get(pid, pid.title())
        alias = (prefix.lower() + "-" + re.sub(r"[^a-z0-9.]+", "-", mid.lower())).strip("-")[:60]
        ctx, mout = limits.get(pid, {}).get(mid, (None, None))
        base.update({
            "id": mid,
            "name": f"{prefix} · {pretty_model_name(mid)}",
            "alias": alias,
            "enabled": True,
            "contextWindow": ctx or DEFAULT_CTX,
        })
        if mout:
            base["maxOutput"] = mout
        else:
            base.pop("maxOutput", None)
        return base

    for pid, ids in cands.items():
        if pid in prov_map and ids:
            prov_map[pid]["models"] = [_build_entry(pid, m) for m in ids]
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    chmod_owner_only(target)

    jobs = [(pid, mid) for pid, ids in cands.items() if pid in prov_map for mid in ids]

    def _run_job(pm: tuple[str, str]):
        ok, code, ms = probe(pm[0], pm[1])
        return pm[0], pm[1], ok, code, ms

    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(_run_job, jobs))

    keep: dict[str, list[tuple[int, str]]] = {}
    failures: dict[str, int] = {}
    latencies: dict[tuple[str, str], int | None] = {}
    for pid, mid, ok, code, ms in results:
        latencies[(pid, mid)] = ms
        if ok:
            keep.setdefault(pid, []).append((ms if isinstance(ms, int) else 99999, mid))
        else:
            k = str(code)
            failures[k] = failures.get(k, 0) + 1

    data = json.loads(target.read_text(encoding="utf-8"))
    prov_map = {str(p.get("id")): p for p in data.get("providers", []) if isinstance(p, dict)}
    old_data = json.loads(backup.read_text(encoding="utf-8")) if backup and backup.is_file() else data
    old_map = {str(p.get("id")): p for p in old_data.get("providers", []) if isinstance(p, dict)}

    kept_summary: dict[str, list[dict[str, Any]]] = {}
    for pid in cands:
        if pid not in prov_map:
            continue
        chosen = [mid for _, mid in sorted(keep.get(pid, []))[:max_per_router]]
        if chosen:
            by_id = {str(m.get("id")): m for m in prov_map[pid].get("models", [])}
            prov_map[pid]["models"] = [by_id[mid] for mid in chosen if mid in by_id]
        else:
            prov_map[pid]["models"] = old_map.get(pid, {}).get("models", [])
        kept_summary[pid] = [
            {
                "id": m.get("id"),
                "name": m.get("name"),
                "contextWindow": m.get("contextWindow"),
                "latencyMs": latencies.get((pid, str(m.get("id")))),
            }
            for m in prov_map[pid].get("models", [])
        ]

    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    chmod_owner_only(target)
    cache_out = write_windows_cache(data, target=cache_target)

    stamp = last_refresh_path()
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(time.strftime("%Y-%m-%dT%H:%M:%S") + "\n", encoding="utf-8")

    return {
        "ok": True,
        "tested": len(results),
        "passed": sum(len(v) for v in keep.values()),
        "kept": sum(len(v) for v in kept_summary.values()),
        "failuresByCode": failures,
        "routerErrors": router_errors,
        "byProvider": kept_summary,
        "cachePath": str(cache_out),
    }
