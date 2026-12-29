---
name: model-hub
description: On-demand loopback Model Hub for Google Antigravity. Keeps your default plan untouched at zero router RAM on boot, and turns on OpenRouter, OmniRoute, and FreeLLMAPI via agy-byom only when you say "hub on". Use when setting up Model Hub, switching with "hub on" / "hub off" / "hub status", refreshing tool-call-verified models, or diagnosing OR · / Omni · / Free · picker entries.
---

# Qualixar Model Hub (Default Plan First, Free Routers On Demand)

## Modes
- **DEFAULT (every reboot):** Antigravity Desktop App talks straight to Google with your native models untouched. Zero router daemons start on boot (`0 MB` hub RAM).
- **HUB (on demand):** Antigravity Desktop App routes through the loopback `agy-byom` gateway (`127.0.0.1:24180`). Native models pass through to Google; route-prefixed models go to your configured local routers.

| Picker Prefix | Route | Local Loopback Port |
|---|---|---|
| *(no prefix)* | Native Antigravity models (Google direct) | — |
| `OR ·` | OpenRouter (reached directly via gateway HTTPS) | `:24180` |
| `Omni ·` | Hardened OmniRoute (`v3.8.56+`, OAuth pooling OFF, API-key/free providers only) | `127.0.0.1:20128` |
| `Free ·` | FreeLLMAPI local router (personal experimentation and backup) | `127.0.0.1:3001` |

## First-Time Guided Setup (Zero Secrets in Chat)
When the user asks to set up Model Hub:
1. Back up Antigravity `settings.json` before modifying anything.
2. Ask which providers they want enabled (OpenRouter, OmniRoute, FreeLLMAPI, optional offline Ollama `32K`).
3. Verify/install missing runtimes (`git`, `node` v20+, `python3`, `agy-byom` v1.5.13+ / v1.6.0+ with SHA256 check).
4. Create `~/.antigravity-hub.env` with `chmod 600` (placeholders only) and pause so the user edits it privately. Remind them to set a hard credit limit and enable Zero Data Retention (ZDR) in OpenRouter privacy settings.
5. Enforce security invariants:
   - Bind EVERY router strictly to `127.0.0.1` (never `0.0.0.0`).
   - OmniRoute: `OMNIROUTE_SERVER_HOST=127.0.0.1`, `REQUIRE_API_KEY=true` (verify unauthenticated `HTTP 401`), and keep Google/Antigravity OAuth account pooling strictly OFF (Terms Section 6).
   - Never install boot-autostart LaunchAgents/systemd units in OS startup directories; keep start/stop scripts under `~/.local/share/agy-hub/`.
   - Set `chmod 600` on `agy-byom`'s `config.json` and warn clearly that keys stay plaintext on disk (never commit to Git or sync to cloud storage).
6. Run `scripts/refresh_models.py` to discover free models, test EVERY candidate with `agy-byom test-tools --provider "$P" --model "$M" --json`, drop all failures (422, 429, 400, 404, 403, timeout), label passing models with `OR ·` / `Omni ·` / `Free ·`, capture real `contextWindow` / `maxOutput` limits, and sync once (`agy-byom sync-antigravity`).
7. Ask the user to restart Antigravity once (Antigravity reads its model endpoint only at launch).

## Everyday Commands (Agent Runs These)
- **"hub on"** -> `agy-hub on`: starts loopback servers for this session, auto-refreshes tool-call tests if the last test is older than 3 days, syncs passing models, then asks the user to restart Antigravity once.
- **"hub off"** -> `agy-hub off`: runs `agy-byom sync-antigravity --remove` to strip injected router entries cleanly. If Antigravity is still routed through the gateway, servers stay alive until restart so active chats do not break; after restarting Antigravity, run `agy-hub stop` (or reboot).
- **"hub stop"** -> `agy-hub stop`: stops local router servers (refuses while a live Antigravity session still uses the gateway).
- **"hub status"** -> `agy-hub status`: reports current mode, listening loopback ports, per-process RAM, last tool-call test age, and boot-autostart cleanliness.

## Troubleshooting
| Symptom | Cause | Fix |
|---|---|---|
| All models fail after reboot | Hub was left synced, but nothing auto-starts at boot | Run `agy-hub on` (keep Hub) or `agy-hub off` + restart |
| HTTP 429 on an `OR ·` / `Omni ·` / `Free ·` model | Free-tier upstream rate limit | Pick another prefixed model or switch back to a native model |
| HTTP 400 `"Closing quote expected"` on huge sessions | Gateway body limit in older `agy-byom` | Upgrade to `agy-byom` v1.6.0+, or start a fresh chat / `agy-hub off` |
| Picker shows old models | Antigravity has not restarted yet | Quit and reopen Antigravity once |

## Hard Safety Rules & Honest Limits
- NEVER ask the user to paste API keys in chat, and NEVER print keys, tokens, emails, or config file contents.
- NEVER enable Antigravity/Google OAuth account pooling in OmniRoute or any third-party proxy.
- Switching between pure default mode and Hub mode always takes one Antigravity restart.
- Free tiers enforce rate limits (`HTTP 429`); treat Model Hub as a backup when native quota runs low, not a full replacement.
