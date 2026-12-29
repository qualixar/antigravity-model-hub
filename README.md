# Qualixar Antigravity Model Hub

An on-demand, loopback-only **Model Hub plugin and skill** for **Google Antigravity**.

Keep your default Antigravity plan untouched with **0 MB of background router RAM on boot**. Whenever your native quota runs low, type **`hub on`** in any chat to spin up local loopback routers (`127.0.0.1` only), verify real tool-calling across free models automatically, drop every broken model before it enters your dropdown, and label every working route cleanly (`OR ·`, `Omni ·`, `Free ·`). Type **`hub off`** to remove all injected entries cleanly.

## Architecture (Loopback `127.0.0.1` Only)

| Mode / Component | Picker Prefix | Local Port | Measured RAM | Security & Rules |
|---|---|---|---|---|
| **Default Mode** | *(no prefix)* | Google direct | `0 MB` hub | Native Gemini & Claude models untouched; zero boot autostart |
| **`agy-byom` Gateway** (`v1.5.13` / `v1.6.0+`) | *(dispatcher)* | `127.0.0.1:24180` | `~90 MB` | Routes native straight through; dispatches prefixed models; OpenRouter direct via gateway (`OR ·`) |
| **OmniRoute** (`v3.8.56+`) | `Omni ·` | `127.0.0.1:20128` | `~310 MB` | `OMNIROUTE_SERVER_HOST=127.0.0.1` + `REQUIRE_API_KEY=true` (`HTTP 401` lock); **Google/Antigravity OAuth pooling OFF** |
| **FreeLLMAPI** | `Free ·` | `127.0.0.1:3001` | `~75 MB` | Personal backup and experimentation; extra free provider keys unlock more models |

## Measured Tool-Call Verification (29 Dec 2026)

Every candidate model earns its place in the picker with a passing `agy-byom test-tools` probe:

- **80** free models discovered across OpenRouter, OmniRoute, and FreeLLMAPI
- **25** passed real tool-call verification (`8 OR ·`, `10 Omni ·`, `7 Free ·`)
- **55** real failures dropped instead of crashing in your picker (`29` HTTP `422`, `14` HTTP `429`, `7` HTTP `400`, `3` HTTP `404`, `1` HTTP `403`, `1` timeout)
- **Fastest live replies:** `Free · mistral small 3.2 24b` (`~0.5s`), `Free · llama 3.3 70b` (`~0.6s`), `OR · lfm 3 1.7b` (`~1.1s`)
- **Auto-refresh:** `agy-hub on` automatically re-tests all candidates whenever the last verification is older than 3 days

## Install as an Antigravity Plugin (Zero Terminal Required)

Copy the setup prompt from [qualixar.com/blog/antigravity-model-hub](https://qualixar.com/blog/antigravity-model-hub) or paste this directly into Google Antigravity:

```text
Install the Qualixar Model Hub plugin from https://github.com/qualixar/antigravity-model-hub into my Antigravity plugins folder (~/.gemini/config/plugins/antigravity-model-hub), then follow its skills/model-hub/SKILL.md guide step by step. Never ask me to paste raw API keys in chat, never enable Google OAuth account pooling, keep every router bound to 127.0.0.1 with zero boot autostart, and test every free model with real tool calls before syncing.
```

## Manual Developer Install

```bash
git clone https://github.com/qualixar/antigravity-model-hub.git \
  ~/.gemini/config/plugins/antigravity-model-hub

mkdir -p ~/.local/bin ~/.local/share/agy-hub
cp ~/.gemini/config/plugins/antigravity-model-hub/scripts/agy-hub ~/.local/bin/agy-hub
cp ~/.gemini/config/plugins/antigravity-model-hub/scripts/refresh_models.py ~/.local/share/agy-hub/refresh_models.py
chmod +x ~/.local/bin/agy-hub
```

Then open Antigravity and say **`Set up Qualixar Model Hub`** (or after setup, just **`hub on`**, **`hub off`**, **`hub status`**).

## Honest Limits

1. Antigravity reads its model endpoint only at launch, so switching between pure default mode and Hub mode always requires one Antigravity restart.
2. Free tiers enforce upstream rate limits (`HTTP 429`). Treat Model Hub as a backup when your native quota runs low, not a full replacement.
3. FreeLLMAPI lists hundreds of models, but most require optional free provider keys (such as Groq, Cerebras, Google AI Studio, or Mistral) in your local `.env`.
4. `chmod 600` restricts `agy-byom`'s `config.json` to your OS user account, but resolved keys remain plaintext on disk. Never commit `config.json` to Git or sync it to cloud drives.

## License

MIT — built by [Qualixar](https://qualixar.com) (AI Reliability Engineering).
