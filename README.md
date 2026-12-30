<p align="center">
  <img src="assets/banner.png" alt="Qualixar Antigravity Model Hub — On-demand loopback Model Hub for Google Antigravity" width="100%">
</p>

<h1 align="center">
  <img src="assets/logo.svg" width="38" height="38" alt="Qualixar Model Hub logo" align="absmiddle">&nbsp;
  Qualixar Antigravity Model Hub
</h1>

<p align="center">
  <b>An on-demand, loopback-only Model Hub plugin for Google Antigravity.</b><br>
  Keep your default Antigravity plan untouched at <b>0 MB boot RAM</b>. Say <code>hub on</code> to wake up local <code>127.0.0.1</code> routers, tool-call test every free model automatically, load real per-model context windows (105k to 1M), and manage everything from chat or the built-in side-pane dashboard.
</p>

<p align="center">
  <a href="https://github.com/qualixar/antigravity-model-hub/stargazers">
    <img alt="Star on GitHub" src="https://img.shields.io/badge/%E2%AD%90_Star_this_repo_on_GitHub-FBBC04?style=for-the-badge&logo=github&logoColor=111318">
  </a>
  &nbsp;
  <a href="https://youtu.be/Nmf-8shmoLg">
    <img alt="Watch 19-Min 4K60 Walkthrough on YouTube" src="https://img.shields.io/badge/%E2%96%B6_Watch_19--Min_4K60_Walkthrough-FF0000?style=for-the-badge&logo=youtube&logoColor=white">
  </a>
  &nbsp;
  <a href="https://qualixar.com/research/blog/antigravity-model-hub">
    <img alt="Illustrated Setup Guide on Qualixar" src="https://img.shields.io/badge/Full_Guide_&_Architecture-4285F4?style=for-the-badge&logo=googlechrome&logoColor=white">
  </a>
</p>

<p align="center">
  <a href="https://github.com/qualixar/antigravity-model-hub/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/qualixar/antigravity-model-hub?style=flat&color=4285F4"></a>
  <a href="https://github.com/qualixar/antigravity-model-hub/releases"><img alt="Release" src="https://img.shields.io/github/v/release/qualixar/antigravity-model-hub?color=34A853"></a>
  <a href="https://github.com/qualixar/antigravity-model-hub/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/qualixar/antigravity-model-hub/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-171B26"></a>
  <img alt="macOS, Windows, Linux" src="https://img.shields.io/badge/macOS%20%7C%20Windows%20%7C%20Linux-supported-EA4335">
  <img alt="Antigravity Plugin + MCP App" src="https://img.shields.io/badge/Antigravity-Plugin%20%2B%20MCP%20App-4285F4">
</p>

<p align="center">
  <a href="#watch-the-full-19-minute-4k60-walkthrough">YouTube Walkthrough</a> ·
  <a href="#see-it-working">Demo</a> ·
  <a href="#one-copy-paste-setup-no-terminal-struggle">One-Prompt Setup</a> ·
  <a href="#before-vs-after-in-antigravity">Screenshots</a> ·
  <a href="#live-side-pane-dashboard-mcp-app">Dashboard</a> ·
  <a href="#architecture-and-loopback-ports">Architecture</a> ·
  <a href="#measured-tool-call-and-context-window-results">Verified Results</a> ·
  <a href="#capabilities">Capabilities</a> ·
  <a href="#developer-cli-reference">CLI</a> ·
  <a href="#security-rules-and-honest-limits">Honest Limits</a>
</p>

> **If this saves you from hitting quota walls in Antigravity, please [star this repository on GitHub](https://github.com/qualixar/antigravity-model-hub) first.** Stars keep new free-router tests, `agy-byom` updates, and Antigravity compatibility fixes coming.

---

## Watch the Full 19-Minute 4K60 Walkthrough

<p align="center">
  <a href="https://youtu.be/Nmf-8shmoLg">
    <img src="assets/demo/video-walkthrough-thumb.jpg" alt="Watch on YouTube: Run Antigravity Free — 13 Features Claude & Codex Don't Have (25 Verified Free Models)" width="90%">
  </a>
</p>

<p align="center">
  <b>▶ <a href="https://youtu.be/Nmf-8shmoLg">Watch on YouTube: Run Antigravity Free — 13 Features Claude &amp; Codex Don't Have (4K60, English + Hindi Audio)</a></b><br>
  <sub>Live demos of all 13 December Antigravity features, the 80-model tool-call audit (25 passed / 55 failed), OmniRoute <code>127.0.0.1</code> HTTP 401 hardening, and the complete multi-port architecture map (pause at <code>18:17</code>).</sub><br>
  <sub>Companion Illustrated Guide: <a href="https://qualixar.com/research/blog/antigravity-model-hub">qualixar.com/research/blog/antigravity-model-hub</a> · Product Page: <a href="https://qualixar.com/products/antigravity-model-hub">qualixar.com/products/antigravity-model-hub</a></sub>
</p>

---

## See It Working

<p align="center">
  <img src="assets/demo/hub-demo.gif" alt="Live demo: 25 tool-verified free models inside Antigravity, real tool-call PASS/FAIL filter, and OmniRoute 127.0.0.1 HTTP 401 lock" width="92%">
</p>

<p align="center">
  <sub>Full 720p clip: <a href="assets/demo/hub-demo.mp4"><code>assets/demo/hub-demo.mp4</code></a> · Every model shown passed a live <code>agy-byom test-tools</code> probe before reaching the picker.</sub>
</p>

---

## Before vs. After in Antigravity

<table>
  <tr>
    <td align="center" width="33%" valign="top">
      <img src="assets/screenshots/picker-before-default.webp" width="100%" alt="Default Antigravity model picker with 0 MB hub RAM">
      <br><b>Before: Default Mode (0 MB boot RAM)</b><br>
      <sub>Antigravity talks straight to Google. Zero router processes run on reboot.</sub>
    </td>
    <td align="center" width="33%" valign="top">
      <img src="assets/screenshots/picker-after-hub-dark.webp" width="100%" alt="Hub Mode in Dark Theme showing 25 verified OR, Omni, and Free models">
      <br><b>After: Hub Mode — Dark (25 Verified)</b><br>
      <sub>Say <code>hub on</code>. Only tool-verified <code>OR ·</code>, <code>Omni ·</code>, and <code>Free ·</code> routes appear.</sub>
    </td>
    <td align="center" width="33%" valign="top">
      <img src="assets/screenshots/picker-after-hub-light.webp" width="100%" alt="Hub Mode in Light Theme showing 25 verified OR, Omni, and Free models">
      <br><b>After: Hub Mode — Light (25 Verified)</b><br>
      <sub>Native Google &amp; Claude models stay intact right above the free routes.</sub>
    </td>
  </tr>
</table>

---

## Live Side-Pane Dashboard (MCP App)

The plugin ships a built-in **Antigravity MCP App** (`ui://model-hub/dashboard.html`) that adapts cleanly between the narrow side pane (`aux_pane`) and the full left-sidebar view (`global`). It follows your light or dark host theme automatically, displays an **Advertised Context Mix** bar, proportional per-model context bars, provider filter chips, sorting, and a collapsible **Security &amp; Reliability Doctor** drawer — with zero secrets ever leaving disk.

<table>
  <tr>
    <td align="center" width="50%" valign="top">
      <img src="assets/screenshots/sidecar-dashboard-dark.webp" width="100%" alt="Qualixar Model Hub dashboard in Dark Theme showing mode, loopback RAM, ports, proportional context bars, Vision and Audio capability badges, provider filters, and 7/7 PASS Doctor checks">
      <br><b>Dark Theme</b><br>
      <sub>Container-query cards, proportional context bars (105k–1M), <code>Vision</code>/<code>Audio</code> badges, and live 7/7 PASS Doctor checks.</sub>
    </td>
    <td align="center" width="50%" valign="top">
      <img src="assets/screenshots/sidecar-dashboard-light.webp" width="100%" alt="Qualixar Model Hub dashboard in Light Theme showing mode, loopback RAM, ports, proportional context bars, Vision and Audio capability badges, provider filters, and 7/7 PASS Doctor checks">
      <br><b>Light Theme</b><br>
      <sub>Matches Antigravity's light host theme automatically via <code>styles.variables</code>.</sub>
    </td>
  </tr>
</table>

<sub>Captured from the <code>v1.0.4</code> UI showing representative routes across <code>OR ·</code>, <code>Omni ·</code>, and <code>Free ·</code> with real modality badges, color-coded <code>LIVE · HUB ON</code> / <code>OFFLINE · HUB OFF</code> buttons, and 8s visibility-gated auto-refresh; your live dashboard displays every passing route in your local catalog.</sub>

---

## One Copy-Paste Setup (No Terminal Struggle)

**Even if your Mac, Windows, or Linux computer does not have Python, Node.js, Git, or Ollama installed yet**, copy this **one prompt** and paste it directly into your **Antigravity Desktop App**:

```text
Act as my patient, beginner-friendly local setup engineer for Qualixar Antigravity Model Hub (https://github.com/qualixar/antigravity-model-hub).

Core design:
- DEFAULT mode: Antigravity talks straight to Google with my native plan untouched. Zero router processes start when my computer boots (0 MB RAM).
- ON-DEMAND HUB mode: Whenever I type "hub on" in any chat, start the local loopback hub (127.0.0.1 only), verify working free models with real tool-call tests, extract each model's REAL context window (105k to 1M), drop every failing model, label passing routes cleanly (OR ·, Omni ·, Free ·), and ask me to restart Antigravity once. Whenever I type "hub off", remove router models cleanly and stop the local servers after I restart.

Strict safety rules before running any command:
- NEVER ask me to paste a raw API key directly into this chat, and NEVER print any API key, token, email, or config file contents in terminal output.
- Back up my existing Antigravity settings.json BEFORE changing anything.
- Bind EVERY local router and gateway strictly to 127.0.0.1 (loopback only).
- NEVER enable Google or Antigravity OAuth account pooling in any third-party router (keep Google credentials strictly inside Antigravity under Terms Section 6).
- Pull ONLY from official verified sources:
  * https://github.com/qualixar/antigravity-model-hub (this plugin, MCP dashboard, dynamic context hook, and CLI)
  * https://github.com/minhdevtry/agy-byom (v1.6.0+ required — fixes the 32 MiB JSON truncation HTTP 400 bug on large chats; verify SHA256 checksums)
  * https://github.com/cheaper-inference/OmniRoute (v3.8.56+, loopback + API-key auth required, OAuth pooling OFF)
  * https://github.com/tashfeenahmed/freellmapi (personal experimentation and backup, not production)
  * https://ollama.com (optional offline local weights only; skip :cloud tags)

Execute in this exact order:

STEP 1 — Ask Simple Questions First (Wait for My Answers):
Ask which free or local providers I want enabled in my Model Hub:
  1. OpenRouter (OR · prefix — free models via gateway; optional $10 lifetime credit lifts the free cap from 50 to 1,000 requests/day)
  2. OmniRoute v3.8.56+ (Omni · prefix — port 127.0.0.1:20128, API-key/free providers ONLY, OAuth pooling strictly OFF)
  3. FreeLLMAPI (Free · prefix — port 127.0.0.1:3001, personal backup; optional free keys like Groq/Cerebras/Mistral unlock more models)
  4. Optional Offline Ollama (127.0.0.1:11434 — local weights with OLLAMA_CONTEXT_LENGTH=32768)
  5. Standard Model Hub (1 + 2 + 3 on demand)

STEP 2 — Auto-Install Missing Runtimes & Clone the Plugin:
Detect my OS (macOS, Windows, or Linux) and check for git, node (v20+), python3 (3.9+), and (if chosen) ollama. Install anything missing from official installers.
Clone https://github.com/qualixar/antigravity-model-hub into ~/.gemini/config/plugins/antigravity-model-hub (or %USERPROFILE%\.gemini\config\plugins\antigravity-model-hub on Windows) and wire scripts/agy-hub onto PATH.

STEP 3 — Private Local .env File for API Keys (Zero Secrets in Chat):
Create ~/.antigravity-hub.env with owner-only permissions (chmod 600 on macOS/Linux) containing placeholders only for the providers I picked (OPENROUTER_API_KEY, OMNIROUTE_API_KEY, optional free provider keys, plus OMNIROUTE_SERVER_HOST=127.0.0.1 and REQUIRE_API_KEY=true).
Pause and show me the exact file path so I can open ~/.antigravity-hub.env privately, paste my keys, save it, and reply "saved". Remind me to set a hard credit limit and turn on Zero Data Retention (ZDR) in OpenRouter privacy settings before using free models.

STEP 4 — Configure On-Demand Loopback Routers (Zero Boot Autostart):
- Load ~/.antigravity-hub.env privately without echoing any value.
- Do NOT install persistent boot-autostart LaunchAgents or systemd units — store on-demand launchers under ~/.local/share/agy-hub/ so rebooting always returns to 0 MB router RAM.
- If OmniRoute selected: write OMNIROUTE_SERVER_HOST=127.0.0.1 and REQUIRE_API_KEY=true in ~/.omniroute/.env (chmod 600), keep OAuth pooling OFF, and verify both 127.0.0.1:20128 binding and HTTP 401 on an unauthenticated request to /v1/models.
- If FreeLLMAPI selected: bind strictly to 127.0.0.1:3001.
- If Ollama selected: set OLLAMA_CONTEXT_LENGTH=32768 so Antigravity does not hit HTTP 400 on 4K defaults.

STEP 5 — Install agy-byom v1.6.0+ Gateway + Tool-Call Filter + Real Context Windows:
- Install agy-byom v1.6.0+ (verify SHA256), bind strictly to 127.0.0.1:24180, and chmod 600 its config.json (reminding me resolved keys remain plaintext on disk — never commit or cloud-sync it).
- Run `agy-hub refresh` to discover free models, test EVERY candidate with `agy-byom test-tools`, drop all failures (422, 429, 400, 404, 403, timeout), label passing routes cleanly (OR ·, Omni ·, Free ·), capture real contextWindow/maxOutput into model_windows.json, and sync once (`agy-byom sync-antigravity`).

STEP 6 — Run Doctor, Verify & State Honest Limits Plainly:
Run `agy-hub doctor`, show the PASS/FAIL summary table (tested vs passing per prefix + real context windows), remind me to restart Antigravity once, and note plainly:
- Switching between pure default mode and Hub mode always takes one Antigravity restart.
- Free tiers enforce rate limits (HTTP 429); treat Model Hub as a backup when native quota runs low, not a full replacement.
- Remind me I can now open the Model Hub side-pane dashboard anytime by asking "Open Model Hub dashboard".
```

---

## Architecture and Loopback Ports

```mermaid
flowchart LR
  AGY["Google Antigravity App<br/>Native + Prefixed Picker"] -->|"Default Mode (0 MB boot RAM)"| GOOG["Google Cloud Direct<br/>Gemini & Claude"]
  AGY -->|"Hub Mode ('hub on')<br/>127.0.0.1:24180"| BYOM["agy-byom v1.6.0+<br/>Loopback Gateway"]
  BYOM -->|"Native models pass-through<br/>(no 32 MiB truncation)"| GOOG
  BYOM -->|"OR · prefix (HTTPS)"| OR["OpenRouter<br/>ZDR + Free Tier"]
  BYOM -->|"Omni · prefix<br/>127.0.0.1:20128"| OMNI["OmniRoute v3.8.56+<br/>401 Lock · OAuth OFF"]
  BYOM -->|"Free · prefix<br/>127.0.0.1:3001"| FREE["FreeLLMAPI<br/>Local Backup Router"]
  BYOM -.->|"Local · (optional)<br/>127.0.0.1:11434"| OLL["Ollama (32K Context)"]
```

| Mode / Component | Picker Prefix | Loopback Address | Typical RAM | Security & Behavior |
|---|---|---|---|---|
| **Default Mode** | *(no prefix)* | Google direct | `0 MB` hub | Native Gemini & Claude untouched; zero boot autostart |
| **`agy-byom` v1.6.0+ Gateway** | *(dispatcher)* | `127.0.0.1:24180` | `~22–90 MB` | Streams large native chats past 32 MiB without JSON truncation; reaches OpenRouter directly |
| **OmniRoute v3.8.56+** | `Omni ·` | `127.0.0.1:20128` | `~80–350 MB` | `OMNIROUTE_SERVER_HOST=127.0.0.1` + `REQUIRE_API_KEY=true` (`HTTP 401` lock); **OAuth pooling OFF** |
| **FreeLLMAPI** | `Free ·` | `127.0.0.1:3001` | `~58–80 MB` | Fast personal backup (`0.5s`–`0.6s`); extra free keys unlock additional upstream models |
| **Ollama *(optional)*** | `Local ·` | `127.0.0.1:11434` | Model-dependent | Offline local weights with `OLLAMA_CONTEXT_LENGTH=32768` |

---

## Measured Tool-Call and Advertised Context-Window Results

Every route earns its slot in the picker by passing a live tool-call handshake (`agy-byom test-tools`), and its advertised `contextWindow` is pulled straight from each router's `/v1/models` endpoint instead of guessing a flat `200k` or `512k`:

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="assets/screenshots/tool-call-filter.webp" width="100%" alt="Real tool-call PASS/FAIL verification via agy-byom test-tools">
      <b>Live tool-call gate (29 Dec 2026):</b> <b>80</b> candidate routes probed → <b>25 routes passed</b> (<code>8 OR ·</code>, <code>10 Omni ·</code>, <code>7 Free ·</code>; some models appear on more than one router) and <b>55 failures dropped</b> (<code>29</code> HTTP 422, <code>14</code> HTTP 429 rate limits, <code>7</code> HTTP 400, <code>3</code> HTTP 404, <code>1</code> HTTP 403, <code>1</code> timeout).
    </td>
    <td width="50%" valign="top">
      <img src="assets/screenshots/omniroute-hardening.webp" width="100%" alt="OmniRoute loopback 127.0.0.1 port lock and HTTP 401 unauthenticated shield">
      <b>Hardened loopback check:</b> OmniRoute bound strictly to <code>127.0.0.1:20128</code>, unauthenticated requests blocked with <code>HTTP 401</code>, Google/Antigravity OAuth pooling kept strictly OFF.
    </td>
  </tr>
</table>

### Advertised Context Windows Synced from `/v1/models` (No Flat 200k Defaults)

| Model Route | Picker Label | Advertised Window |
|---|---|---|
| FreeLLMAPI | `Free · llama 3.3 70b`, `Free · mistral small 3.2 24b` | `105k` (`104,857`) |
| FreeLLMAPI | `Free · free router` | `160k` (`160,000`) |
| OpenRouter / FreeLLMAPI | `OR · free`, `Free · kilo auto`, `Free · auto`, `Free · qwen3.8 27b` | `200k–210k` |
| OpenRouter / OmniRoute | `OR ·` / `Omni ·` `lfm 3 1.7b`, `flint v1.1`, `gemma 4 31b it`, `nemotron 3 nano` | `256k–262k` |
| FreeLLMAPI | `Free · nemotron 3.5 lightning` | `839k` (`838,860`) |
| OpenRouter / OmniRoute | `OR ·` / `Omni ·` `nemotron 3.5 lightning`, `super vl`, `toolcall`, `particle 1`, `intellect 4` | `1M` (`1,000,000–1,048,576`) |

---

## Capabilities

1. **Live `Hub On` / `Hub Off` Hot-Toggle (`hub on` / `hub off` / `hub stop`):** Automatic `settings.json` backup before every change. When Antigravity is attached to `127.0.0.1:24180`, `hub off` immediately stops OmniRoute (`:20128`) and FreeLLMAPI (`:3001`) — including detached `--daemon` processes — and disables router models on `:24180` so `Hub Off` and `Hub On` switch live with **zero Antigravity restart**. When Antigravity is unattached, `hub off` stops all three servers down to `0 MB` RAM.
2. **MCP Server + Live Side-Pane Dashboard (`antigravity-model-hub`):** Six zero-dependency stdio MCP tools (`hub_dashboard`, `hub_status`, `hub_models`, `hub_doctor`, `hub_mode`, `hub_refresh`) so Antigravity can check status, sync windows, and open the visual dashboard without shell friction.
3. **Dynamic Per-Model Context Hook (`hooks.json`):** Strictly advisory `PreInvocation` hook reading secret-free `model_windows.json`. Understands Gemini (`512k`/`1M`), Claude 5.5 (`512k`/`1M`) vs legacy Claude (`200k`), and every router model (`105k`–`1.05M`), and alerts **`🚨 OVER MODEL WINDOW`** if you switch a large chat onto a smaller-window free model. Silent under `50%` fill and yields automatically if you already run a personal global context hook.
4. **Security, Vision &amp; Reliability Doctor (`agy-hub doctor`):** Flags `agy-byom < v1.6.0` (the 32 MiB JSON truncation HTTP 400 bug), verifies vision-capable models declare `"image"` in `inputs` with a valid `routing.multimodalModel` fallback, checks `127.0.0.1` binding, OmniRoute `HTTP 401` lock, `0600` secret file permissions, and zero boot-autostart cleanliness. Run `agy-hub doctor --vision` to send a real 64×64 red PNG through `127.0.0.1:24180` and verify pixel comprehension live.
5. **Real Context Windows, Vision/Audio Modalities &amp; 3-Day Auto-Refresh:** Extracts real `contextWindow`, `maxOutput`, and input modalities (`text`, `image`, `audio`) from OpenRouter, OmniRoute, FreeLLMAPI, and optional local Ollama (`/api/show`), re-tests free models automatically after 3 days on `hub on`, or syncs metadata in ~2 seconds via `--windows-only`.
6. **1-Command Clean Rollback:** `agy-hub off` strips every injected model entry cleanly; backups stay under `~/.local/share/agy-hub/backups/`.

---

## Developer CLI Reference

### Install Manually (macOS / Linux / Windows)

```bash
git clone https://github.com/qualixar/antigravity-model-hub.git \
  ~/.gemini/config/plugins/antigravity-model-hub

chmod +x ~/.gemini/config/plugins/antigravity-model-hub/scripts/agy-hub \
  ~/.gemini/config/plugins/antigravity-model-hub/scripts/launch-mcp \
  ~/.gemini/config/plugins/antigravity-model-hub/scripts/launch-hook

ln -sf ~/.gemini/config/plugins/antigravity-model-hub/scripts/agy-hub ~/.local/bin/agy-hub
```

On Windows PowerShell:

```powershell
git clone https://github.com/qualixar/antigravity-model-hub.git `
  "$env:USERPROFILE\.gemini\config\plugins\antigravity-model-hub"
# Run via: %USERPROFILE%\.gemini\config\plugins\antigravity-model-hub\scripts\agy-hub.cmd status
```

### Everyday Commands

```bash
agy-hub status                    # Mode, loopback ports, RAM per process, boot-autostart check
agy-hub doctor                    # Full security, vision-config & agy-byom >= v1.6.0 check
agy-hub doctor --vision           # Also send a live PNG through :24180 to verify vision end-to-end
agy-hub models                    # Verified models with real context windows & modalities (zero secrets)
agy-hub on                        # Start loopback routers, refresh if >3d old, sync passing models
agy-hub refresh --windows-only    # Sync real contextWindow/maxOutput from routers (~2s)
agy-hub refresh                   # Full live tool-call discovery & filtering
agy-hub off                       # Remove router entries cleanly from Antigravity
agy-hub stop                      # Stop loopback routers after restarting Antigravity
```

Add `--json` to any command for scriptable JSON output.

---

## Security Rules and Honest Limits

- **Zero secrets in chat or stdout:** Never paste raw API keys into chat. Store keys in `~/.antigravity-hub.env` (`chmod 600`). `agy-byom`'s `config.json` is restricted to `chmod 600`, but resolved keys remain plaintext on disk — never commit it to Git or sync it to cloud drives.
- **No OAuth account pooling:** Keep Google/Antigravity OAuth pooling strictly OFF in OmniRoute and every third-party router (Antigravity Terms Section 6).
- **Zero-restart hot toggle once attached:** Attaching a fresh Antigravity window to `127.0.0.1:24180` takes one initial launch; after that, `hub off` and `hub on` switch live inside that session without restarting Antigravity (stopping OmniRoute &amp; FreeLLMAPI immediately when OFF, or stopping all three down to `0 MB` when unattached).
- **Free-tier rate limits (`HTTP 429`):** Upstream free models enforce per-minute and daily caps. Treat Model Hub as a reliable backup lane when native quota runs low, not a drop-in replacement for paid SLAs.
- **Requires `agy-byom >= v1.6.0`:** Earlier versions (`<= v1.5.13`) truncated native passthrough bodies at `32 MiB`, triggering `HTTP 400 Invalid JSON payload received. Closing quote expected in string` on large chats. `agy-hub doctor` flags this automatically.
- **Vision, audio &amp; inline video scope:** Images (`image/*`) and audio (`audio/*`) forward cleanly to multimodal OpenRouter, OmniRoute, FreeLLMAPI, and Ollama routes once `inputs` is synced. Inline `video/*` over OpenAI-compatible routers is not yet translated by `agy-byom v1.6.0` (use native Google Gemini models for inline video until upstream `agy-byom` adds `video_url` translation).

---

## Credits &amp; License

Built on top of the open-source ecosystem: [agy-byom](https://github.com/minhdevtry/agy-byom), [OmniRoute](https://github.com/cheaper-inference/OmniRoute), [FreeLLMAPI](https://github.com/tashfeenahmed/freellmapi), and [Ollama](https://ollama.com).

**MIT License** — built by [Qualixar](https://qualixar.com) (AI Reliability Engineering).

<p align="center">
  <a href="https://github.com/qualixar/antigravity-model-hub/stargazers">
    <img alt="Star Qualixar Antigravity Model Hub on GitHub" src="https://img.shields.io/badge/%E2%AD%90_Found_this_useful%3F_Star_qualixar%2Fantigravity--model--hub-4285F4?style=for-the-badge&logo=github&logoColor=white">
  </a>
</p>
