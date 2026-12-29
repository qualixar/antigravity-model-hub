#!/usr/bin/env python3
"""
Qualixar Model Hub — Free Model Discovery, Real Tool-Call Verification & Route-Prefix Sync.
Discovers free models across OpenRouter, OmniRoute (127.0.0.1:20128), and FreeLLMAPI (127.0.0.1:3001),
runs a real `agy-byom test-tools` call on every candidate, drops every failing model (422/429/400/404/403/timeout),
labels passing models cleanly (`OR ·`, `Omni ·`, `Free ·`), captures real contextWindow/maxOutput metadata,
and writes a secret-free `model_windows.json` cache. Never prints API keys, tokens, or config contents.
"""
import copy
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

def default_byom_config() -> str:
    if os.environ.get("AGY_BYOM_CONFIG"):
        return os.path.expanduser(os.environ["AGY_BYOM_CONFIG"])
    if platform.system() == "Darwin":
        mac = os.path.expanduser("~/Library/Application Support/agy-byom/config.json")
        if os.path.exists(mac):
            return mac
    return os.path.expanduser("~/.config/agy-byom/config.json")


CFG = default_byom_config()
HUB_DIR = os.path.expanduser("~/.local/share/agy-hub")
BK = os.path.join(HUB_DIR, "backups")
WINDOWS_CACHE = os.path.join(HUB_DIR, "model_windows.json")
CAP = int(os.environ.get("HUB_CAP", "15"))  # max verified models kept per router
DEFAULT_CTX = 200_000


def env_from(path: str) -> dict:
    out = {}
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line.startswith("export "):
                    line = line[len("export "):]
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return out


def get_models(url: str, key: str) -> list:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r).get("data", [])


def extract_limits(m: dict):
    if not isinstance(m, dict):
        return None, None
    top = m.get("top_provider") if isinstance(m.get("top_provider"), dict) else {}
    ctx = None
    for val in (
        m.get("context_length"),
        m.get("contextWindow"),
        m.get("context_window"),
        m.get("max_context_window"),
        m.get("max_input_tokens"),
        top.get("context_length"),
    ):
        try:
            iv = int(val)
            if iv >= 4096:
                ctx = iv
                break
        except (TypeError, ValueError):
            continue

    mout = None
    for val in (
        m.get("max_output_tokens"),
        m.get("maxOutput"),
        m.get("max_completion_tokens"),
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


def pretty(mid: str) -> str:
    base = mid.split("/")[-1].replace(":free", "")
    return re.sub(r"[-_]+", " ", base).strip()


def write_windows_cache(cfg_dict: dict):
    models_map = {}
    for p in cfg_dict.get("providers", []):
        pid = str(p.get("id") or "")
        for m in p.get("models", []):
            if not isinstance(m, dict):
                continue
            mid = str(m.get("id") or "").strip()
            alias = str(m.get("alias") or "").strip()
            name = str(m.get("name") or "").strip()
            ctx = m.get("contextWindow")
            mout = m.get("maxOutput")
            try:
                ctx_i = int(ctx) if ctx else DEFAULT_CTX
            except (TypeError, ValueError):
                ctx_i = DEFAULT_CTX
            entry = {"contextWindow": ctx_i, "maxOutput": mout, "provider": pid, "id": mid, "name": name}
            for key in (
                mid,
                alias,
                name,
                f"byom/{mid}",
                f"byom/{alias}" if alias else "",
                f"byom/{mid.replace('/', '-')}",
            ):
                if key:
                    models_map[key.lower()] = entry
    os.makedirs(os.path.dirname(WINDOWS_CACHE), exist_ok=True)
    tmp = f"{WINDOWS_CACHE}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"updatedAt": time.strftime("%Y-%m-%dT%H:%M:%S"), "models": models_map}, fh, indent=2)
    os.replace(tmp, WINDOWS_CACHE)
    os.chmod(WINDOWS_CACHE, 0o644)


def fetch_all_router_catalogs(env_map: dict):
    specs = [
        ("openrouter", "https://openrouter.ai/api/v1/models", "OPENROUTER_API_KEY"),
        ("omniroute", "http://127.0.0.1:20128/v1/models", "OMNIROUTE_API_KEY"),
        ("freellmapi", "http://127.0.0.1:3001/v1/models", "FREELLMAPI_API_KEY"),
    ]
    catalogs, limits = {}, {}
    for pid, url, key_name in specs:
        try:
            items = get_models(url, env_map.get(key_name, os.environ.get(key_name, "")))
            catalogs[pid] = items
            limits[pid] = {str(m.get("id")): extract_limits(m) for m in items if isinstance(m, dict) and m.get("id")}
        except Exception as e:
            print(f"{pid} list skipped ({type(e).__name__})")
            catalogs[pid] = []
            limits[pid] = {}
    return catalogs, limits


def main():
    sync_windows_only = "--sync-windows-only" in sys.argv[1:]
    env_map = env_from("~/.antigravity-hub.env")
    catalogs, limits = fetch_all_router_catalogs(env_map)

    if not os.path.exists(CFG):
        print(f"agy-byom config not found at {CFG}; initialize agy-byom providers first.")
        sys.exit(1)

    os.makedirs(BK, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    shutil.copy2(CFG, os.path.join(BK, f"agy-byom-config.{ts}.json"))
    with open(CFG, encoding="utf-8") as fh:
        d = json.load(fh)
    prov = {p["id"]: p for p in d.get("providers", [])}

    if sync_windows_only:
        updated = 0
        for pid, p in prov.items():
            plim = limits.get(pid, {})
            for m in p.get("models", []):
                if not isinstance(m, dict):
                    continue
                ctx, mout = plim.get(m.get("id"), (None, None))
                if ctx:
                    m["contextWindow"] = ctx
                    updated += 1
                if mout:
                    m["maxOutput"] = mout
        with open(CFG, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=2)
        os.chmod(CFG, 0o600)
        write_windows_cache(d)
        print(f"synced contextWindow for {updated} models -> {WINDOWS_CACHE}")
        return

    skip_re = re.compile(
        r"embed|whisper|tts|image|vision-only|rerank|guard|moderation|audio|video|transcri|^claude-|^gpt-4|fusion",
        re.I,
    )
    cands = {"openrouter": [], "omniroute": [], "freellmapi": []}
    for m in catalogs.get("openrouter", []):
        mid = m.get("id", "")
        if (mid.endswith(":free") or mid == "openrouter/free") and "tools" in (
            m.get("supported_parameters") or ["tools"]
        ) and not mid.startswith("~"):
            cands["openrouter"].append(mid)
    for m in catalogs.get("omniroute", []):
        mid = m.get("id", "")
        if mid.endswith(":free") and not skip_re.search(mid) and ":tee" not in mid:
            cands["omniroute"].append(mid)
    for m in catalogs.get("freellmapi", []):
        mid = m.get("id", "")
        if mid and not skip_re.search(mid):
            cands["freellmapi"].append(mid)

    limit_map = {"openrouter": 40, "omniroute": 40, "freellmapi": 45}
    prefix = {"openrouter": "OR", "omniroute": "Omni", "freellmapi": "Free"}
    for k in cands:
        cands[k] = list(dict.fromkeys(cands[k]))[: limit_map[k]]
    print("candidates:", {k: len(v) for k, v in cands.items()})

    def model_entry(pid: str, mid: str):
        base = copy.deepcopy(prov[pid]["models"][0]) if prov[pid].get("models") else {}
        alias = (prefix[pid].lower() + "-" + re.sub(r"[^a-z0-9.]+", "-", mid.lower())).strip("-")[:60]
        ctx, mout = limits.get(pid, {}).get(mid, (None, None))
        base.update({
            "id": mid,
            "name": f"{prefix[pid]} · {pretty(mid)}",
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
        if pid in prov and ids:
            prov[pid]["models"] = [model_entry(pid, m) for m in ids]
    with open(CFG, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=2)
    os.chmod(CFG, 0o600)

    def test_one(pm):
        pid, mid = pm
        try:
            p = subprocess.run(
                ["agy-byom", "test-tools", "--provider", pid, "--model", mid, "--json"],
                capture_output=True,
                text=True,
                timeout=45,
            )
            j = json.loads(p.stdout or "{}")
            return pid, mid, bool(j.get("ok")), j.get("statusCode"), j.get("latencyMs")
        except Exception:
            return pid, mid, False, "timeout", None

    jobs = [(pid, m) for pid, ids in cands.items() for m in ids]
    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(test_one, jobs))

    keep = {}
    for pid, mid, ok, code, ms in res:
        if ok:
            keep.setdefault(pid, []).append((ms or 99999, mid))

    with open(CFG, encoding="utf-8") as fh:
        d = json.load(fh)
    prov = {p["id"]: p for p in d.get("providers", [])}
    for pid in cands:
        if pid not in prov:
            continue
        chosen = [m for _, m in sorted(keep.get(pid, []))[:CAP]]
        if chosen:
            by = {m["id"]: m for m in prov[pid]["models"]}
            prov[pid]["models"] = [by[m] for m in chosen]
        else:
            with open(os.path.join(BK, f"agy-byom-config.{ts}.json"), encoding="utf-8") as old_fh:
                old = json.load(old_fh)
            prov[pid]["models"] = next((p["models"] for p in old.get("providers", []) if p["id"] == pid), [])

    with open(CFG, "w", encoding="utf-8") as fh:
        json.dump(d, fh, indent=2)
    os.chmod(CFG, 0o600)
    write_windows_cache(d)

    fails = {}
    for pid, mid, ok, code, ms in res:
        if not ok:
            fails[str(code)] = fails.get(str(code), 0) + 1
    print("tested:", len(res), "| passed:", sum(len(v) for v in keep.values()), "| failures by HTTP code:", fails)
    for p in d.get("providers", []):
        print(f"\n{p['id']} ({len(p.get('models', []))} kept):")
        lat = {m: ms for pid, m, ok, c, ms in res if pid == p["id"]}
        for m in p.get("models", []):
            print(f"  {m['name']:<44} ctx={m.get('contextWindow')}  {lat.get(m['id'], '')} ms")

    with open(os.path.join(HUB_DIR, "last_refresh"), "w", encoding="utf-8") as fh:
        fh.write(time.strftime("%Y-%m-%dT%H:%M:%S"))


if __name__ == "__main__":
    main()
