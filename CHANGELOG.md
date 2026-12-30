# Changelog

All notable changes to Qualixar Antigravity Model Hub are recorded here. This project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.4] - 2026-12-31

### Improved
- **Color-coded Live vs. Offline button states (`ui/dashboard.html`)**: Header now displays a pulsing green `LIVE · HUB ON` badge (with green `● Hub Live` and red-outlined `Turn Hub Off` action buttons) when active, and a red `OFFLINE · HUB OFF` badge (with blue `Turn Hub On` and red-tinted `● Hub Off` buttons) when stopped, with updated Dark and Light README screenshots.

## [1.0.3] - 2026-12-31

### Fixed
- **Guaranteed OmniRoute & FreeLLMAPI shutdown (`process.py`)**: `stop_servers()` and `stop_router_backends()` now verify loopback ports (`:20128`, `:3001`, and `:24180` when unattached) after `launchctl bootout` / stop scripts and terminate any detached daemon (such as `omniroute serve --daemon`) by its exact verified listening PID so OmniRoute never lingers in RAM when Hub is OFF.
- **Zero-restart live `Hub Off` ↔ `Hub On` hot toggle (`cli.py`, `config.py`, `process.py`)**: When Antigravity is attached to `127.0.0.1:24180`, turning **Hub Off** immediately stops OmniRoute (`:20128`) and FreeLLMAPI (`:3001`), disables all router providers in `agy-byom` so `FetchAvailableModels` serves only native models, and keeps lightweight `:24180` passthrough alive so **Hub Off** and **Hub On** switch live without restarting Antigravity. When Antigravity is unattached, **Hub Off** stops all three servers down to `0 MB` RAM.
- **Clear `HUB ON` / `HUB OFF` Dashboard UI & auto-refresh (`ui/dashboard.html`, `mcp_server.py`)**: Replaced ambiguous `DEFAULT` badge with explicit `HUB ON` / `HUB OFF` badges, dimmed inactive saved catalog when Hub is OFF, added an orphaned-server RAM warning banner with a one-click `Stop Servers (0 MB)` button, added 8-second visibility-gated live status auto-refresh, and added automatic disk-change hot-reloading in `mcp_server.py`.

## [1.0.2] - 2026-12-30

### Fixed
- **Multimodal vision & audio discovery (`discovery.py`, `config.py`)**: Extracted real per-model input modalities (`text`, `image`, `audio`, `video`) from OpenRouter (`architecture.input_modalities`), OmniRoute (`input_modalities` + OpenRouter cross-reference), FreeLLMAPI (`supports_vision`), and optional local Ollama (`/api/show` `capabilities`) instead of cloning text-only `inputs: ["text"]`. Vision-capable models such as `OR · nemotron 3.5 super vl`, `Omni · nemotron 3.5 super vl`, `Omni · gemma 4 31b it`, `OR · particle 1`, and `Free · qwen3.8 27b` now receive attached images cleanly instead of being stripped by the gateway.
- **Automatic `routing.multimodalModel` configuration**: `agy-hub refresh` now sets `routing.multimodalModel` to the best enabled vision route (e.g. `openrouter/nvidia/nemotron-3.5-super-vl:free`) when empty or stale so `multimodalAutoRoute` actually works for text-only models too.

### Added
- **Vision health check & live PNG probe (`doctor.py`, `cli.py`, `mcp_server.py`)**: `hub_doctor` now checks `multimodal_vision_config` (fails closed if any VL/vision/omni model is missing `"image"` in `inputs`) and supports `agy-hub doctor --vision` / `hub_doctor(probe_vision=true)` to send a real 64×64 red PNG through `127.0.0.1:24180` and verify pixel comprehension.
- **Dashboard capability badges (`ui/dashboard.html`)**: Added `Vision` / `Audio` tags on model cards and an interactive `Vision (N)` filter chip.

## [1.0.1] - 2026-12-30

### Changed
- **Upgraded MCP App dashboard UI (`ui/dashboard.html`)**: container-query responsive layout that adapts seamlessly between narrow side panes (`aux_pane`) and wide full views (`global`), adding an Advertised Context Mix bar, proportional per-model context bars scaled to 1M, provider filter chips (`OR ·`, `Omni ·`, `Free ·`), sort dropdown, HTML escaping for dynamic values, host `styles.variables` theming, and a collapsible `Security & Reliability Doctor` drawer (auto-opens on warnings/failures).
- **Updated README dashboard screenshots** with Retina privacy-sanitized captures of both Dark and Light themes (`sidecar-dashboard-dark.webp`, `sidecar-dashboard-light.webp`, and `sidecar-dashboard.webp`).

### Fixed
- **Context hook noise around `/compact` (`src/agy_hub/context_hook.py`)**: skips context alerts on `/compact` prompts (where `PreInvocation` runs before `CHECKPOINT`), widens `>=80%` dedup buckets from `5%` to `10%` so tiny increments (`84.6%` → `85.1%`) do not double-fire, and resets `pr_count` after each `CHECKPOINT` so `steps` reflects post-compact turns.

## [1.0.0] - 2026-12-29

### Added
- **Cross-platform pure-stdlib Python core (`src/agy_hub/`)** supporting macOS, Linux, and Windows with zero external Python dependencies and zero boot autostart (`0 MB` idle RAM on reboot).
- **Antigravity MCP Server + MCP App Sidecar Dashboard (`ui/dashboard.html`)**: opens natively in the side pane (`aux_pane`) and left sidebar (`global`) with live mode status, loopback ports & RAM, searchable verified model catalog with real context windows, Doctor health checks, one-click actions, and light/dark host theming.
- **Real per-model context-window extraction & secret-free cache (`model_windows.json`)**: pulls exact `context_length` / `max_output_tokens` (`105k` to `1.05M`) from OpenRouter, OmniRoute, and FreeLLMAPI instead of flat 200k defaults, plus `--windows-only` fast sync.
- **Advisory dynamic context-window PreInvocation hook (`hooks.json`)**: resolves real windows across Gemini (`512k`/`1M`), Claude 5.x/4.6+ (`512k`/`1M`), legacy Claude (`200k`), and all Hub/BYOM models (`105k`–`1.05M`), and alerts `OVER MODEL WINDOW` when switching a large chat onto a smaller-window router model.
- **Security & Reliability Doctor (`agy-hub doctor` / `hub_doctor`)**: enforces `agy-byom >= v1.6.0` (catches the 32 MiB JSON truncation HTTP 400 bug), loopback-only binding, OmniRoute unauthenticated `HTTP 401` lock, `0600` file permissions, and zero boot-autostart cleanliness.
- **Zero-struggle One-Copy-Paste Setup Prompt** in `README.md`, plus privacy-sanitized Before/After screenshots, custom logo & banner, and demo highlight clip.
