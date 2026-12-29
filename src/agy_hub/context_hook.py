"""Advisory Antigravity PreInvocation hook: dynamic per-model context-window monitor.

Strictly advisory (never emits permission fields, never blocks tool execution):
- Resolves real contextWindow per model from secret-free model_windows.json (105k..1.05M)
- Handles native Gemini (512k Desktop App / 1M IDE & CLI), Claude 5.x/4.6+ (512k/1M),
  and legacy Claude 3.x/4.0-4.5 (200k)
- Tracks max_ctx_seen per model family so switching models never inflates a smaller model's window
- Emits OVER MODEL WINDOW when switching a large chat onto a smaller-window router model
- Silent <50% fill; bucket-deduplicated per (conversation, window, alert_level, bucket)
- Auto-yields if AGY_HUB_DISABLE_CONTEXT_HOOK=1 or if a user's global agy-hook.py already owns it
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from .config import DEFAULT_CTX, byom_config_path, windows_cache_path

SURFACES = ("antigravity", "antigravity-ide", "antigravity-cli")
CHECKPOINT_PCT = 50.0
ROTATE_PCT = 80.0


def _normalize_key(s: str) -> str:
    return "".join(ch if ch.isalnum() else "-" for ch in (s or "").lower()).strip("-")


def load_hub_model_windows(
    cache_path: Path | None = None,
    cfg_path: Path | None = None,
) -> dict[str, int]:
    """Load real contextWindow map (never reads or returns secrets)."""
    out: dict[str, int] = {}

    def _reg(key: str, ctx: int) -> None:
        if not key or ctx < 4096:
            return
        low = key.lower().strip()
        out[low] = ctx
        nk = _normalize_key(low)
        if nk:
            out[nk] = ctx
        if low.startswith("byom/"):
            rest = low[5:]
            out[rest] = ctx
            out[_normalize_key(rest)] = ctx

    wc = cache_path or windows_cache_path()
    try:
        if wc.is_file():
            raw = json.loads(wc.read_text(encoding="utf-8"))
            models = raw.get("models") if isinstance(raw, dict) else None
            if isinstance(models, dict):
                for k, v in models.items():
                    ctx = v.get("contextWindow") if isinstance(v, dict) else v
                    try:
                        _reg(str(k), int(ctx))
                    except (TypeError, ValueError):
                        continue
    except Exception:
        pass

    if not out:
        cfg = cfg_path or byom_config_path()
        try:
            if cfg.is_file():
                raw = json.loads(cfg.read_text(encoding="utf-8"))
                for prov in raw.get("providers", []):
                    if not isinstance(prov, dict):
                        continue
                    for m in prov.get("models", []):
                        if not isinstance(m, dict):
                            continue
                        try:
                            ctx = int(m.get("contextWindow") or 0)
                        except (TypeError, ValueError):
                            continue
                        if ctx < 4096:
                            continue
                        for f in ("id", "alias", "name"):
                            val = m.get(f)
                            if isinstance(val, str) and val.strip():
                                _reg(val, ctx)
                                _reg(f"byom/{val}", ctx)
        except Exception:
            pass
    return out


def lookup_hub_window(model_str: str, table: dict[str, int] | None = None) -> int | None:
    raw = (model_str or "").strip()
    if not raw:
        return None
    low = raw.lower()
    cands = [low]
    for suffix in (
        "-high", "-medium", "-low", "-minimal", "-xhigh",
        " (high)", " (medium)", " (low)", " (xhigh)",
        " high", " medium", " low",
    ):
        if low.endswith(suffix):
            cands.append(low[: -len(suffix)].strip())
    stripped = low[5:] if low.startswith("byom/") else low
    if stripped != low:
        cands.append(stripped)
        for suffix in ("-high", "-medium", "-low", "-minimal", "-xhigh"):
            if stripped.endswith(suffix):
                cands.append(stripped[: -len(suffix)].strip())

    tbl = table if table is not None else load_hub_model_windows()
    for c in cands:
        if c in tbl:
            return tbl[c]
        nc = _normalize_key(c)
        if nc in tbl:
            return tbl[nc]

    if low.startswith(("byom/", "or ·", "omni ·", "free ·", "local ·", "or-", "omni-", "free-", "local-")):
        norm_target = _normalize_key(stripped)
        best_len = 0
        best_ctx = None
        for k, ctx in tbl.items():
            nk = _normalize_key(k)
            if len(nk) >= 6 and (nk in norm_target or norm_target in nk) and len(nk) > best_len:
                best_len = len(nk)
                best_ctx = ctx
        if best_ctx is not None:
            return best_ctx
    return None


def model_family(model_str: str) -> str:
    m = (model_str or "").lower().strip()
    if m.startswith(("byom/", "or ·", "omni ·", "free ·", "local ·", "or-", "omni-", "free-", "local-")):
        return "byom:" + _normalize_key(m)
    if any(k in m for k in ("claude", "sonnet", "opus", "haiku")):
        is_1m = any(v in m for v in ("5-5", "5.5", "opus-5", "sonnet-5", "4-6", "4.6", "1m"))
        return "claude:1m" if is_1m else "claude:legacy"
    if any(k in m for k in ("gemini", "neon", "carbon", "helium", "hydrogen", "orchestrator")):
        return "gemini"
    return "other:" + _normalize_key(m)


def window_limit_for_model(
    model_str: str,
    *,
    surface: str = "antigravity",
    max_ctx_seen: int = 0,
    windows_table: dict[str, int] | None = None,
) -> int:
    m = (model_str or "").lower().strip()
    hub_win = lookup_hub_window(m, table=windows_table)
    if hub_win is not None:
        return hub_win
    if m.startswith(("byom/", "or ·", "omni ·", "free ·", "local ·", "or-", "omni-", "free-", "local-")):
        return DEFAULT_CTX

    if any(k in m for k in ("claude", "sonnet", "opus", "haiku")):
        is_1m = any(v in m for v in ("5-5", "5.5", "opus-5", "sonnet-5", "4-6", "4.6", "1m"))
        if is_1m or max_ctx_seen > 210_000:
            if surface == "antigravity" and max_ctx_seen <= 520_000:
                return 512_000
            return 1_000_000
        return 200_000

    if any(k in m for k in ("gemini", "neon", "carbon", "helium", "hydrogen", "orchestrator")) or m in ("", "auto"):
        if surface == "antigravity" and max_ctx_seen <= 520_000:
            return 512_000
        return 1_000_000

    if max_ctx_seen > 520_000:
        return 1_000_000
    if max_ctx_seen > 210_000:
        return 512_000
    return DEFAULT_CTX


def format_window_label(win: int) -> str:
    if win >= 995_000:
        return "1M" if win <= 1_060_000 else f"{win / 1_000_000:.2f}M"
    return f"{int(round(win / 1000.0))}k"


def _find_transcript(conv_id: str, payload: dict[str, Any]) -> Path | None:
    cands: list[Path] = []
    tp = payload.get("transcriptPath")
    if isinstance(tp, str) and tp:
        cands.append(Path(tp))
    ad = payload.get("artifactDirectoryPath")
    if isinstance(ad, str) and ad:
        cands.append(Path(ad) / ".system_generated" / "logs" / "transcript.jsonl")
    if conv_id and conv_id != "no-conv":
        home = Path.home()
        for surf in SURFACES:
            cands.append(home / ".gemini" / surf / "brain" / conv_id / ".system_generated" / "logs" / "transcript.jsonl")
    return next((p for p in cands if p.is_file()), None)


def read_transcript_metrics(
    tfile: Path,
    *,
    model_fallback: str = "auto",
    windows_table: dict[str, int] | None = None,
) -> dict[str, Any] | None:
    try:
        size = tfile.stat().st_size
        if size <= 2_000_000:
            lines = tfile.read_text(encoding="utf-8", errors="ignore").splitlines()
        else:
            with tfile.open("rb") as fh:
                fh.seek(max(0, size - 262_144))
                lines = fh.read().decode("utf-8", errors="ignore").splitlines()
    except OSError:
        return None

    last_pr = None
    pr_count = 0
    compactions = 0
    max_by_fam: dict[str, int] = {}
    for line in lines:
        if '"CHECKPOINT"' in line:
            try:
                if json.loads(line).get("type") == "CHECKPOINT":
                    compactions += 1
                    pr_count = 0
            except Exception:
                pass
            continue
        if '"PLANNER_RESPONSE"' not in line:
            continue
        try:
            obj = json.loads(line)
            if obj.get("type") == "PLANNER_RESPONSE":
                pr_count += 1
                tot = int(obj.get("input_tokens") or 0) + int(obj.get("cache_read_tokens") or 0)
                if tot > 0:
                    last_pr = obj
                    fam = model_family(str(obj.get("model") or ""))
                    if tot > max_by_fam.get(fam, 0):
                        max_by_fam[fam] = tot
        except Exception:
            continue

    if not last_pr:
        return None

    inp = int(last_pr.get("input_tokens") or 0)
    cached = int(last_pr.get("cache_read_tokens") or 0)
    total_ctx = inp + cached
    fb = (model_fallback or "").strip()
    model = fb if (fb and fb.lower() != "auto") else str(last_pr.get("model") or "auto")
    tposix = tfile.as_posix()
    surface = (
        "antigravity"
        if "/.gemini/antigravity/brain/" in tposix
        else ("antigravity-cli" if "/.gemini/antigravity-cli/brain/" in tposix else "antigravity-ide")
    )
    active_fam = model_family(model)
    win = window_limit_for_model(
        model,
        surface=surface,
        max_ctx_seen=max_by_fam.get(active_fam, 0),
        windows_table=windows_table,
    )
    raw_pct = (total_ctx / max(1, win)) * 100.0
    pct = min(100.0, raw_pct)
    cache_pct = int(round((cached / max(1, total_ctx)) * 100))

    idle_m = None
    created = last_pr.get("created_at")
    if isinstance(created, str) and created:
        try:
            ts = dt.datetime.fromisoformat(created.replace("Z", "+00:00"))
            idle_m = max(0, int((dt.datetime.now(dt.timezone.utc) - ts).total_seconds() // 60))
        except Exception:
            pass

    return {
        "total_ctx": total_ctx,
        "model": model,
        "win": win,
        "pct": pct,
        "raw_pct": raw_pct,
        "cache_pct": cache_pct,
        "idle_m": idle_m,
        "pr_count": pr_count,
        "compactions": compactions,
    }


def format_context_hud(m: dict[str, Any]) -> tuple[str, str]:
    total_ctx = int(m["total_ctx"])
    win = int(m["win"])
    pct = float(m["pct"])
    raw_pct = float(m.get("raw_pct", pct))
    cache_pct = int(m["cache_pct"])
    idle_m = m.get("idle_m")
    pr_count = int(m["pr_count"])
    model = str(m["model"])

    if idle_m is not None:
        warm = "🔥" if (cache_pct >= 50 and idle_m < 45) else "❄️"
        cache_tag = f"{warm} `{cache_pct}%` cached (idle `{idle_m}m`)"
    else:
        cache_tag = f"`{cache_pct}%` cached"

    filled = min(10, max(1, int(round(pct / 10.0))))
    bar = "▓" * filled + "░" * (10 - filled)
    ctx_k = f"{total_ctx / 1000:.1f}k"
    win_k = format_window_label(win)
    comp = int(m.get("compactions") or 0)
    comp_tag = f" · `{comp}` compacts" if comp else ""

    if raw_pct > 100.0:
        badge = "🚨 **OVER MODEL WINDOW**"
        tip = f" — Current context (`{ctx_k}`) exceeds `{model}`'s `{win_k}` limit; switch to a larger-window model or start a fresh chat."
        level = "overflow"
    elif pct >= ROTATE_PCT:
        badge = "🔴 **ROTATE NOW (80%)**"
        tip = " — Past 80% fill; checkpoint state and start a fresh chat."
        level = "rotate80"
    elif pct >= CHECKPOINT_PCT:
        badge = "🟠 **CHECKPOINT / ROTATE (50%)**"
        tip = " — Past 50% fill; consider compacting or rotating to a fresh chat."
        level = "rotate50"
    else:
        badge = "🟢"
        tip = ""
        level = "silent"

    shown = f"{raw_pct:.1f}%" if raw_pct > 100.0 else f"{pct:.1f}%"
    return f"{badge} `{bar}` **Context:** `{ctx_k} / {win_k}` (`{shown}` · {cache_tag} · `{pr_count}` steps{comp_tag} · `{model}`){tip}", level


def _external_context_hook_active() -> bool:
    """Avoid duplicate banners when a user already runs a personal global context hook."""
    if os.environ.get("AGY_HUB_DISABLE_CONTEXT_HOOK") == "1":
        return True
    if os.environ.get("AGY_HUB_FORCE_CONTEXT_HOOK") == "1":
        return False
    global_hooks = Path.home() / ".gemini" / "config" / "hooks.json"
    try:
        if global_hooks.is_file() and "agy-hook.py" in global_hooks.read_text(encoding="utf-8", errors="ignore"):
            return True
    except OSError:
        pass
    return False


def handle_pre_invocation(
    payload: Any,
    *,
    windows_table: dict[str, int] | None = None,
    dedup_dir: Path | None = None,
    ignore_external_hook: bool = False,
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {"injectSteps": []}
    if not ignore_external_hook and _external_context_hook_active():
        return {"injectSteps": []}
    if payload.get("invocationNum") not in (0, None):
        return {"injectSteps": []}
    prompt = str(payload.get("lastUserInput") or "").strip()
    if not prompt or prompt.lower().startswith("/compact"):
        return {"injectSteps": []}

    conv_id = str(payload.get("conversationId") or "no-conv")
    tfile = _find_transcript(conv_id, payload)
    if tfile is None:
        return {"injectSteps": []}
    metrics = read_transcript_metrics(
        tfile,
        model_fallback=str(payload.get("modelName") or "auto"),
        windows_table=windows_table,
    )
    if not metrics:
        return {"injectSteps": []}

    hud, level = format_context_hud(metrics)
    if level not in ("rotate50", "rotate80", "overflow"):
        return {"injectSteps": []}

    step = 5.0 if level == "overflow" else 10.0
    bucket = int(float(metrics["raw_pct"]) // step)
    sig = hashlib.sha256(f"{conv_id}::{metrics['win']}::{level}::{bucket}".encode("utf-8")).hexdigest()[:16]
    mdir = dedup_dir or Path(tempfile.gettempdir())
    marker = mdir / f"agy-hub-ctx-{sig}"
    if marker.exists():
        return {"injectSteps": []}
    try:
        marker.write_text("1", encoding="utf-8")
    except OSError:
        pass

    tag = (
        "MODEL_HUB_OVER_WINDOW"
        if level == "overflow"
        else ("MODEL_HUB_CONTEXT_80" if level == "rotate80" else "MODEL_HUB_CONTEXT_50")
    )
    return {
        "injectSteps": [
            {
                "systemMessage": {
                    "systemMessage": f"[{tag}] Advisory only (do NOT block): {hud}",
                    "metadata": {"user_markdown": hud},
                }
            }
        ]
    }


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        payload = {}
    print(json.dumps(handle_pre_invocation(payload)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
