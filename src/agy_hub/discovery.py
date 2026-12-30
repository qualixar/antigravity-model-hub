"""Live router discovery, real contextWindow & modality extraction, tool-call & vision verification."""

from __future__ import annotations

import base64
import copy
import json
import os
import re
import struct
import subprocess
import time
import urllib.error
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .config import (
    DEFAULT_CTX,
    DEFAULT_PORTS,
    OPTIONAL_OLLAMA_PORT,
    backup_file,
    byom_config_path,
    chmod_owner_only,
    last_refresh_path,
    load_env_privately,
    windows_cache_path,
)

SKIP_RE = re.compile(
    r"embed|whisper|tts|image-gen|dall-e|flux|imagen|vision-only|rerank|guard|moderation|transcri|^claude-|^gpt-4|fusion",
    re.I,
)
VISION_NAME_RE = re.compile(
    r"(?:^|[-_/.:])(vl|vision|omni|pixtral|llava|minicpm-v|internvl|qwen2\.?5-vl|qwen3-vl|gemma-4|gpt-4o|gemini)(?:$|[-_/.:])",
    re.I,
)
ALLOWED_MODALITIES = ("text", "image", "audio", "video")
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
PROVIDER_VISION_PRIORITY = {"openrouter": 0, "omniroute": 1, "freellmapi": 2, "ollama": 3}


def _make_solid_png_b64(width: int = 64, height: int = 64, rgb: tuple[int, int, int] = (234, 32, 32)) -> str:
    """Build a tiny valid solid-color PNG (pure stdlib) for live vision verification."""
    def _chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack("!I", len(payload)) + tag + payload + struct.pack("!I", crc)

    r, g, b = rgb
    raw_row = b"\x00" + bytes([r, g, b]) * width
    raw = raw_row * height
    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw)) + _chunk(b"IEND", b"")
    return base64.b64encode(png).decode("ascii")


def extract_modalities(model_obj: Any) -> list[str]:
    """Extract normalized agy-byom input modalities (['text', 'image', ...]) from any router schema."""
    found: set[str] = {"text"}
    if not isinstance(model_obj, dict):
        return ["text"]

    arch = model_obj.get("architecture") if isinstance(model_obj.get("architecture"), dict) else {}
    raw_lists = [
        arch.get("input_modalities"),
        model_obj.get("input_modalities"),
        model_obj.get("inputs"),
    ]
    for lst in raw_lists:
        if isinstance(lst, list):
            for item in lst:
                val = str(item or "").strip().lower()
                if val in ALLOWED_MODALITIES:
                    found.add(val)

    modality_str = str(arch.get("modality") or model_obj.get("modality") or "").strip().lower()
    if modality_str:
        lhs = modality_str.split("->", 1)[0]
        for tok in re.split(r"[+,/\s]+", lhs):
            if tok in ALLOWED_MODALITIES:
                found.add(tok)

    if model_obj.get("supports_vision") is True or model_obj.get("supportsImages") is True:
        found.add("image")
    if model_obj.get("supports_audio") is True or model_obj.get("supportsAudio") is True:
        found.add("audio")
    if model_obj.get("supports_video") is True or model_obj.get("supportsVideo") is True:
        found.add("video")

    caps = model_obj.get("capabilities")
    if isinstance(caps, list):
        for cap in caps:
            c = str(cap or "").strip().lower()
            if c in ("vision", "image"):
                found.add("image")
            elif c == "audio":
                found.add("audio")
            elif c == "video":
                found.add("video")
    elif isinstance(caps, dict):
        if caps.get("vision") is True or caps.get("image") is True:
            found.add("image")
        if caps.get("audio") is True:
            found.add("audio")
        if caps.get("video") is True:
            found.add("video")

    return [m for m in ALLOWED_MODALITIES if m in found]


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


def list_vision_candidates(cfg_dict: dict[str, Any]) -> list[str]:
    """Return enabled vision-capable 'provider/model' refs ordered best-first."""
    candidates: list[tuple[int, int, int, int, str]] = []
    for prov in cfg_dict.get("providers", []):
        if not isinstance(prov, dict) or prov.get("enabled") is False:
            continue
        pid = str(prov.get("id") or "")
        prio = PROVIDER_VISION_PRIORITY.get(pid, 10)
        for m in prov.get("models", []):
            if not isinstance(m, dict) or m.get("enabled") is False:
                continue
            mid = str(m.get("id") or "").strip()
            inputs = [str(x).lower() for x in (m.get("inputs") or []) if isinstance(x, str)]
            if not mid or "image" not in inputs:
                continue
            is_generic = 1 if mid in ("openrouter/free", "free-router", "auto", "kilo-auto") else 0
            is_named_vl = 0 if VISION_NAME_RE.search(mid) else 1
            ctx = int(m.get("contextWindow") or DEFAULT_CTX)
            candidates.append((is_generic, prio, -ctx, is_named_vl, f"{pid}/{mid}"))
    candidates.sort()
    return [c[-1] for c in candidates]


def select_multimodal_model(cfg_dict: dict[str, Any]) -> str | None:
    """Pick the best enabled vision-capable 'provider/model' ref for routing.multimodalModel."""
    cands = list_vision_candidates(cfg_dict)
    return cands[0] if cands else None


def _ensure_multimodal_routing(cfg_dict: dict[str, Any]) -> str | None:
    """Ensure routing.multimodalModel points to a valid enabled vision model if blank or stale."""
    routing = cfg_dict.setdefault("routing", {})
    if not isinstance(routing, dict):
        return None
    current = str(routing.get("multimodalModel") or "").strip()
    valid_refs: set[str] = set()
    for prov in cfg_dict.get("providers", []):
        if not isinstance(prov, dict) or prov.get("enabled") is False:
            continue
        pid = str(prov.get("id") or "")
        for m in prov.get("models", []):
            if not isinstance(m, dict) or m.get("enabled") is False:
                continue
            inputs = [str(x).lower() for x in (m.get("inputs") or []) if isinstance(x, str)]
            mid = str(m.get("id") or "").strip()
            if mid and "image" in inputs:
                valid_refs.add(f"{pid}/{mid}")
                valid_refs.add(mid)
                if m.get("alias"):
                    valid_refs.add(str(m["alias"]))

    if current and current in valid_refs:
        return current
    best = select_multimodal_model(cfg_dict)
    if best:
        routing["multimodalModel"] = best
        return best
    return current or None


def write_windows_cache(cfg_dict: dict[str, Any], target: Path | None = None) -> Path:
    """Write a secret-free mapping of model identifiers -> real contextWindow & inputs for hooks & UI."""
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
            raw_inputs = m.get("inputs")
            inputs = (
                [str(x).lower() for x in raw_inputs if isinstance(x, str) and x.strip()]
                if isinstance(raw_inputs, list) and raw_inputs
                else ["text"]
            )
            entry = {
                "contextWindow": ctx_i,
                "maxOutput": m.get("maxOutput"),
                "inputs": inputs,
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


def fetch_ollama_models(port: int = OPTIONAL_OLLAMA_PORT, timeout: int = 3) -> list[dict[str, Any]]:
    """Optionally query local Ollama /api/tags + /api/show to get real context lengths & vision capabilities."""
    base = f"http://127.0.0.1:{port}"
    try:
        with urllib.request.urlopen(f"{base}/api/tags", timeout=timeout) as resp:
            tags = json.load(resp).get("models", [])
    except Exception:
        return []
    if not isinstance(tags, list):
        return []

    items: list[dict[str, Any]] = []
    for entry in tags:
        if not isinstance(entry, dict):
            continue
        mid = str(entry.get("name") or entry.get("model") or "").strip()
        if not mid:
            continue
        info: dict[str, Any] = {"id": mid, "capabilities": []}
        try:
            req = urllib.request.Request(
                f"{base}/api/show",
                data=json.dumps({"model": mid}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout) as r:
                detail = json.load(r)
            if isinstance(detail, dict):
                if isinstance(detail.get("capabilities"), list):
                    info["capabilities"] = detail["capabilities"]
                mi = detail.get("model_info") if isinstance(detail.get("model_info"), dict) else {}
                for k, v in mi.items():
                    if str(k).endswith(".context_length"):
                        try:
                            iv = int(v)
                            if iv >= 4096:
                                info["context_length"] = iv
                                break
                        except (TypeError, ValueError):
                            pass
        except Exception:
            pass
        items.append(info)
    return items


def fetch_router_catalogs(
    env_map: dict[str, str] | None = None,
    fetcher=_fetch_models_http,
    include_ollama: bool = False,
) -> tuple[
    dict[str, list[dict[str, Any]]],
    dict[str, dict[str, tuple[int | None, int | None]]],
    dict[str, str],
]:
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

    if include_ollama:
        ollama_items = fetch_ollama_models()
        catalogs["ollama"] = ollama_items
        limits["ollama"] = {
            str(m.get("id")): extract_limits(m)
            for m in ollama_items
            if isinstance(m, dict) and m.get("id")
        }
    return catalogs, limits, errors


def _build_modality_index(catalogs: dict[str, list[dict[str, Any]]]) -> dict[str, dict[str, list[str]]]:
    """Map provider -> model_id -> normalized inputs list, cross-referencing OpenRouter for OmniRoute IDs."""
    mod_map: dict[str, dict[str, list[str]]] = {}
    for pid, items in catalogs.items():
        mod_map[pid] = {}
        for m in items:
            if isinstance(m, dict) and m.get("id"):
                mod_map[pid][str(m["id"])] = extract_modalities(m)
    return mod_map


def _lookup_modalities(
    pid: str,
    mid: str,
    mod_map: dict[str, dict[str, list[str]]],
    existing_inputs: Any = None,
) -> list[str]:
    direct = mod_map.get(pid, {}).get(mid)
    if direct:
        return direct
    if pid == "omniroute" and mid.startswith("openrouter/"):
        stripped = mid[len("openrouter/"):]
        from_or = mod_map.get("openrouter", {}).get(stripped)
        if from_or:
            return from_or
    if isinstance(existing_inputs, list) and existing_inputs:
        clean = [str(x).lower() for x in existing_inputs if str(x).lower() in ALLOWED_MODALITIES]
        if clean:
            return [m for m in ALLOWED_MODALITIES if m in set(clean) | {"text"}]
    return ["text"]


def probe_vision(
    model_id: str,
    *,
    port: int | None = None,
    timeout: int = 25,
) -> dict[str, Any]:
    """Send a real 16x16 red PNG to agy-byom and verify the model actually sees it (not stripped)."""
    gw_port = port or DEFAULT_PORTS["gateway"]
    url = f"http://127.0.0.1:{gw_port}/v1beta/models/{model_id}:generateContent"
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": "What single color is this solid image? Reply with one word only."},
                    {"inlineData": {"mimeType": "image/png", "data": _make_solid_png_b64()}},
                ],
            }
        ]
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            status = resp.status
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:240]
        exc.close()
        return {"ok": False, "model": model_id, "statusCode": exc.code, "error": body, "latencyMs": int((time.monotonic() - t0) * 1000)}
    except Exception as exc:
        return {"ok": False, "model": model_id, "statusCode": None, "error": str(exc), "latencyMs": int((time.monotonic() - t0) * 1000)}

    latency_ms = int((time.monotonic() - t0) * 1000)
    try:
        parsed = json.loads(raw)
        parts = parsed.get("candidates", [{}])[0].get("content", {}).get("parts", [])
        text = " ".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
    except Exception:
        text = raw[:240]

    low = text.lower()
    stripped_signals = (
        "not supported by selected model",
        "cannot see",
        "cannot view",
        "unable to view",
        "no image",
        "image not available",
    )
    if any(sig in low for sig in stripped_signals):
        return {
            "ok": False,
            "model": model_id,
            "statusCode": status,
            "stripped": True,
            "reply": text[:200],
            "latencyMs": latency_ms,
        }
    saw_red = any(w in low for w in ("red", "crimson", "scarlet"))
    return {
        "ok": bool(status == 200 and saw_red),
        "model": model_id,
        "statusCode": status,
        "stripped": False,
        "reply": text[:200],
        "latencyMs": latency_ms,
    }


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
    raw_data = json.loads(target.read_text(encoding="utf-8"))
    has_ollama = any(
        isinstance(p, dict) and p.get("id") == "ollama" and p.get("enabled") is not False
        for p in raw_data.get("providers", [])
    )
    catalogs, limits, errors = fetch_router_catalogs(fetcher=fetcher, include_ollama=has_ollama)
    mod_map = _build_modality_index(catalogs)

    backup_file(target)
    data = raw_data
    updated = 0
    vision_count = 0
    audio_count = 0
    for prov in data.get("providers", []):
        if not isinstance(prov, dict):
            continue
        pid = str(prov.get("id") or "")
        plim = limits.get(pid, {})
        for m in prov.get("models", []):
            if not isinstance(m, dict):
                continue
            mid = str(m.get("id") or "")
            ctx, mout = plim.get(mid, (None, None))
            if ctx:
                m["contextWindow"] = ctx
                updated += 1
            if mout:
                m["maxOutput"] = mout
            inputs = _lookup_modalities(pid, mid, mod_map, m.get("inputs"))
            m["inputs"] = inputs
            if m.get("enabled") is not False:
                if "image" in inputs:
                    vision_count += 1
                if "audio" in inputs:
                    audio_count += 1

    mm_model = _ensure_multimodal_routing(data)
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    chmod_owner_only(target)
    cache_out = write_windows_cache(data, target=cache_target)
    return {
        "ok": True,
        "updated": updated,
        "visionModels": vision_count,
        "audioModels": audio_count,
        "multimodalModel": mm_model,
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
    """Discover free models, tool-call test every candidate, keep only PASS, capture real windows & modalities."""
    target = cfg_path or byom_config_path()
    if not target.is_file():
        return {"ok": False, "error": f"agy-byom config not found at {target}"}

    max_per_router = cap if cap is not None else int(os.environ.get("HUB_CAP", "15"))
    data = json.loads(target.read_text(encoding="utf-8"))
    has_ollama = any(
        isinstance(p, dict) and p.get("id") == "ollama" and p.get("enabled") is not False
        for p in data.get("providers", [])
    )
    catalogs, limits, router_errors = fetch_router_catalogs(fetcher=fetcher, include_ollama=has_ollama)
    mod_map = _build_modality_index(catalogs)
    backup = backup_file(target)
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
        inputs = _lookup_modalities(pid, mid, mod_map)
        base.update({
            "id": mid,
            "name": f"{prefix} · {pretty_model_name(mid)}",
            "alias": alias,
            "enabled": True,
            "contextWindow": ctx or DEFAULT_CTX,
            "inputs": inputs,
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
                "inputs": m.get("inputs") or ["text"],
                "latencyMs": latencies.get((pid, str(m.get("id")))),
            }
            for m in prov_map[pid].get("models", [])
        ]

    # Also update Ollama modalities/windows if Ollama is enabled
    if has_ollama and "ollama" in prov_map:
        for m in prov_map["ollama"].get("models", []):
            if not isinstance(m, dict):
                continue
            mid = str(m.get("id") or "")
            ctx, mout = limits.get("ollama", {}).get(mid, (None, None))
            if ctx:
                m["contextWindow"] = ctx
            if mout:
                m["maxOutput"] = mout
            m["inputs"] = _lookup_modalities("ollama", mid, mod_map, m.get("inputs"))

    mm_model = _ensure_multimodal_routing(data)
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
        "multimodalModel": mm_model,
        "failuresByCode": failures,
        "routerErrors": router_errors,
        "byProvider": kept_summary,
        "cachePath": str(cache_out),
    }
