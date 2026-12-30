"""Unit tests for Doctor version guard, MCP server JSON-RPC contract, and plugin manifests."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agy_hub.config import is_hub_synced, set_byom_providers_enabled  # noqa: E402
from agy_hub.doctor import parse_semver, run_doctor  # noqa: E402
from agy_hub.mcp_server import APP_MIME, APP_URI, handle_rpc  # noqa: E402


class DoctorAndMcpTests(unittest.TestCase):
    def test_doctor_flags_pre_1_6_0_agy_byom_truncation_bug(self) -> None:
        self.assertEqual(parse_semver("agy-byom v1.5.13"), (1, 5, 13))
        self.assertEqual(parse_semver("agy-byom v1.6.0"), (1, 6, 0))
        old = run_doctor(byom_version_str="agy-byom v1.5.13")
        ver_check = next(c for c in old["checks"] if c["id"] == "agy_byom_version")
        self.assertEqual(ver_check["status"], "FAIL")
        self.assertIn("32 MiB", ver_check["detail"])

        new = run_doctor(byom_version_str="agy-byom v1.6.0")
        ver_ok = next(c for c in new["checks"] if c["id"] == "agy_byom_version")
        self.assertEqual(ver_ok["status"], "PASS")

    def test_doctor_flags_misconfigured_vl_model_and_passes_when_fixed(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "config.json"
            cfg.write_text(json.dumps({
                "routing": {"multimodalAutoRoute": True, "multimodalModel": ""},
                "providers": [{
                    "id": "openrouter",
                    "enabled": True,
                    "models": [{"id": "nvidia/nemotron-3.5-super-vl:free", "inputs": ["text"], "contextWindow": 1000000}],
                }],
            }))
            try:
                os.chmod(cfg, 0o600)
            except OSError:
                pass
            bad = run_doctor(byom_version_str="agy-byom v1.6.0", cfg_path=cfg)
            mm_bad = next(c for c in bad["checks"] if c["id"] == "multimodal_vision_config")
            self.assertEqual(mm_bad["status"], "FAIL")
            self.assertIn("nemotron-3.5-super-vl", mm_bad["detail"])

            cfg.write_text(json.dumps({
                "routing": {"multimodalAutoRoute": True, "multimodalModel": "openrouter/nvidia/nemotron-3.5-super-vl:free"},
                "providers": [{
                    "id": "openrouter",
                    "enabled": True,
                    "models": [{"id": "nvidia/nemotron-3.5-super-vl:free", "inputs": ["text", "image", "video"], "contextWindow": 1000000}],
                }],
            }))
            good = run_doctor(
                byom_version_str="agy-byom v1.6.0",
                cfg_path=cfg,
                probe_vision_live=True,
                vision_prober=lambda mid: {"ok": True, "model": mid, "reply": "Red", "latencyMs": 850},
            )
            mm_ok = next(c for c in good["checks"] if c["id"] == "multimodal_vision_config")
            self.assertEqual(mm_ok["status"], "PASS")
            self.assertIn("1 vision-enabled", mm_ok["detail"])

    def test_hot_toggle_provider_enable_disable_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td) / "config.json"
            state = Path(td) / "enabled_providers.json"
            settings = Path(td) / "settings.json"
            settings.write_text(json.dumps({"customModelsConfig": {"customModels": {"OR · free": {"label": "OR · free"}}}}))
            cfg.write_text(json.dumps({
                "providers": [
                    {"id": "openrouter", "enabled": True, "models": [{"id": "openrouter/free", "inputs": ["text", "image"]}]},
                    {"id": "ollama", "enabled": False, "models": [{"id": "llava", "inputs": ["text", "image"]}]},
                ]
            }))
            self.assertTrue(is_hub_synced(settings_path=settings, cfg_path=cfg))

            disabled = set_byom_providers_enabled(False, cfg_path=cfg, state_path=state)
            self.assertEqual(disabled, ["openrouter"])
            self.assertFalse(is_hub_synced(settings_path=settings, cfg_path=cfg))

            # Doctor still reports PASS (not false WARN) while Hub is hot-disabled
            doc_off = run_doctor(byom_version_str="agy-byom v1.6.0", cfg_path=cfg)
            mm_off = next(c for c in doc_off["checks"] if c["id"] == "multimodal_vision_config")
            self.assertEqual(mm_off["status"], "PASS")
            self.assertIn("Hub currently OFF", mm_off["detail"])

            restored = set_byom_providers_enabled(True, cfg_path=cfg, state_path=state)
            self.assertEqual(restored, ["openrouter"])
            self.assertTrue(is_hub_synced(settings_path=settings, cfg_path=cfg))
            data = json.loads(cfg.read_text())
            self.assertFalse(data["providers"][1]["enabled"])

    def test_mcp_rpc_initialize_tools_and_dashboard_resource(self) -> None:
        init = handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "antigravity-model-hub")

        tools = handle_rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        names = {t["name"] for t in tools}
        self.assertEqual(names, {"hub_dashboard", "hub_status", "hub_models", "hub_doctor", "hub_mode", "hub_refresh"})
        dash_tool = next(t for t in tools if t["name"] == "hub_dashboard")
        self.assertEqual(dash_tool["_meta"]["ui"]["resourceUri"], APP_URI)

        res_list = handle_rpc({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})["result"]["resources"]
        self.assertEqual(res_list[0]["uri"], APP_URI)
        self.assertEqual(res_list[0]["mimeType"], APP_MIME)

        read_res = handle_rpc({"jsonrpc": "2.0", "id": 4, "method": "resources/read", "params": {"uri": APP_URI}})["result"]["contents"][0]
        self.assertIn("Qualixar Model Hub", read_res["text"])
        self.assertIn("Star on GitHub", read_res["text"])
        self.assertIn("HUB OFF", read_res["text"])
        self.assertIn("Stop Servers (0 MB)", read_res["text"])

        dash_call = handle_rpc({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "hub_dashboard", "arguments": {}}})["result"]
        self.assertIn("structuredContent", dash_call)
        self.assertIn("status", dash_call["structuredContent"])

    def test_plugin_manifests_are_valid_and_complete(self) -> None:
        pj = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(pj["name"], "antigravity-model-hub")
        self.assertEqual(pj["logo"], "assets/logo.svg")
        self.assertTrue((ROOT / pj["logo"]).is_file())
        self.assertEqual(len(pj["suggestedPrompts"]), 3)

        mj = json.loads((ROOT / "mcp_config.json").read_text(encoding="utf-8"))
        self.assertIn("antigravity-model-hub", mj["mcpServers"])

        hj = json.loads((ROOT / "hooks.json").read_text(encoding="utf-8"))
        self.assertIn("PreInvocation", hj["antigravity-model-hub-context"])
        self.assertNotIn("PreToolUse", hj["antigravity-model-hub-context"])


if __name__ == "__main__":
    unittest.main()
