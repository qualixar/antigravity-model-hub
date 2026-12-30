"""Unit tests for real contextWindow extraction, tool-call filtering, and secret-free cache."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agy_hub.discovery import (  # noqa: E402
    _make_solid_png_b64,
    extract_limits,
    extract_modalities,
    refresh_models,
    select_multimodal_model,
    sync_windows_only,
    write_windows_cache,
)


class DiscoveryWindowsTests(unittest.TestCase):
    def test_extract_limits_across_router_shapes(self) -> None:
        self.assertEqual(extract_limits({"context_length": 1048576, "top_provider": {"max_completion_tokens": 65536}}), (1048576, 65536))
        self.assertEqual(extract_limits({"context_window": 104857}), (104857, None))
        self.assertEqual(extract_limits({"context_length": 160000, "max_output_tokens": 200000}), (160000, 40000))
        self.assertEqual(extract_limits({}), (None, None))

    def test_extract_modalities_across_openrouter_omniroute_freellmapi_ollama(self) -> None:
        self.assertEqual(
            extract_modalities({"architecture": {"input_modalities": ["text", "image", "video"]}}),
            ["text", "image", "video"],
        )
        self.assertEqual(
            extract_modalities({"input_modalities": ["text", "audio", "image", "video"]}),
            ["text", "image", "audio", "video"],
        )
        self.assertEqual(
            extract_modalities({"supports_vision": True}),
            ["text", "image"],
        )
        self.assertEqual(
            extract_modalities({"capabilities": ["completion", "vision", "tools"]}),
            ["text", "image"],
        )
        self.assertEqual(extract_modalities({}), ["text"])

    def test_png_probe_fixture_is_valid_png(self) -> None:
        import base64
        raw = base64.b64decode(_make_solid_png_b64())
        self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))

    def test_write_windows_cache_never_leaks_api_keys(self) -> None:
        cfg = {
            "providers": [
                {
                    "id": "openrouter",
                    "apiKey": "sk-or-v1-SUPER-SECRET-KEY-9999",
                    "models": [
                        {
                            "id": "nvidia/nemotron-3.5-super-vl:free",
                            "name": "OR · nemotron 3.5 super vl",
                            "alias": "or-nem-vl",
                            "contextWindow": 1000000,
                            "maxOutput": 131072,
                            "inputs": ["text", "image", "video"],
                        }
                    ],
                }
            ]
        }
        with tempfile.TemporaryDirectory() as td:
            out = write_windows_cache(cfg, target=Path(td) / "model_windows.json")
            raw = out.read_text(encoding="utf-8")
            self.assertNotIn("SUPER-SECRET", raw)
            parsed = json.loads(raw)
            entry = parsed["models"]["or · nemotron 3.5 super vl"]
            self.assertEqual(entry["contextWindow"], 1000000)
            self.assertEqual(entry["inputs"], ["text", "image", "video"])

    def test_sync_windows_only_updates_real_limits_modalities_and_multimodal_model(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_p = Path(td) / "config.json"
            cache_p = Path(td) / "model_windows.json"
            cfg_p.write_text(json.dumps({
                "routing": {"multimodalAutoRoute": True, "multimodalModel": ""},
                "providers": [
                    {
                        "id": "openrouter",
                        "enabled": True,
                        "models": [
                            {"id": "nvidia/nemotron-3.5-super-vl:free", "name": "OR · nemotron 3.5 super vl", "alias": "or-vl", "contextWindow": 200000, "inputs": ["text"]},
                        ],
                    },
                    {
                        "id": "freellmapi",
                        "enabled": True,
                        "models": [
                            {"id": "llama-3.3-70b", "name": "Free · llama 3.3 70b", "alias": "free-llama", "contextWindow": 200000, "inputs": ["text"]},
                            {"id": "qwen3.8-27b", "name": "Free · qwen3.8 27b", "alias": "free-qwen", "contextWindow": 200000, "inputs": ["text"]},
                        ],
                    },
                ],
            }))

            def fake_fetch(url, _key):
                if "openrouter.ai" in url:
                    return [{"id": "nvidia/nemotron-3.5-super-vl:free", "context_length": 1000000, "architecture": {"input_modalities": ["text", "image", "video"]}}]
                if "3001" in url:
                    return [
                        {"id": "llama-3.3-70b", "context_window": 104857, "supports_vision": False},
                        {"id": "qwen3.8-27b", "context_window": 209715, "supports_vision": True},
                    ]
                return []

            res = sync_windows_only(cfg_path=cfg_p, cache_target=cache_p, fetcher=fake_fetch)
            self.assertTrue(res["ok"])
            self.assertEqual(res["updated"], 3)
            self.assertEqual(res["visionModels"], 2)
            self.assertEqual(res["multimodalModel"], "openrouter/nvidia/nemotron-3.5-super-vl:free")
            updated = json.loads(cfg_p.read_text())
            self.assertEqual(updated["providers"][0]["models"][0]["inputs"], ["text", "image", "video"])
            self.assertEqual(updated["providers"][1]["models"][0]["contextWindow"], 104857)
            self.assertEqual(updated["providers"][1]["models"][0]["inputs"], ["text"])
            self.assertEqual(updated["providers"][1]["models"][1]["inputs"], ["text", "image"])
            self.assertEqual(updated["routing"]["multimodalModel"], "openrouter/nvidia/nemotron-3.5-super-vl:free")
            cache = json.loads(cache_p.read_text())
            self.assertEqual(cache["models"]["free · llama 3.3 70b"]["contextWindow"], 104857)

    def test_refresh_models_drops_failures_and_preserves_per_model_modalities(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_p = Path(td) / "config.json"
            cache_p = Path(td) / "model_windows.json"
            cfg_p.write_text(json.dumps({
                "routing": {"multimodalAutoRoute": True, "multimodalModel": ""},
                "providers": [
                    {"id": "openrouter", "enabled": True, "models": [{"id": "old:free", "name": "OR · old", "alias": "or-old", "contextWindow": 200000, "inputs": ["text"]}]}
                ],
            }))

            def fake_fetch(url, _key):
                if "openrouter.ai" in url:
                    return [
                        {"id": "nvidia/nemotron-3.5-super-vl:free", "context_length": 1000000, "supported_parameters": ["tools"], "architecture": {"input_modalities": ["text", "image", "video"]}},
                        {"id": "b/broken:free", "context_length": 128000, "supported_parameters": ["tools"]},
                    ]
                return []

            def fake_probe(_pid, mid):
                if mid == "nvidia/nemotron-3.5-super-vl:free":
                    return True, 200, 420
                return False, 422, 900

            res = refresh_models(cap=5, cfg_path=cfg_p, cache_target=cache_p, fetcher=fake_fetch, probe=fake_probe)
            self.assertTrue(res["ok"])
            self.assertEqual(res["tested"], 2)
            self.assertEqual(res["passed"], 1)
            self.assertEqual(res["failuresByCode"], {"422": 1})
            self.assertEqual(res["multimodalModel"], "openrouter/nvidia/nemotron-3.5-super-vl:free")
            kept = json.loads(cfg_p.read_text())["providers"][0]["models"]
            self.assertEqual(len(kept), 1)
            self.assertEqual(kept[0]["id"], "nvidia/nemotron-3.5-super-vl:free")
            self.assertEqual(kept[0]["contextWindow"], 1000000)
            self.assertEqual(kept[0]["inputs"], ["text", "image", "video"])

    def test_select_multimodal_model_prefers_dedicated_vl_over_generic_router(self) -> None:
        cfg = {
            "providers": [
                {
                    "id": "openrouter",
                    "enabled": True,
                    "models": [
                        {"id": "openrouter/free", "inputs": ["text", "image"], "contextWindow": 200000},
                        {"id": "nvidia/nemotron-3.5-super-vl:free", "inputs": ["text", "image", "video"], "contextWindow": 1000000},
                    ],
                }
            ]
        }
        self.assertEqual(select_multimodal_model(cfg), "openrouter/nvidia/nemotron-3.5-super-vl:free")


if __name__ == "__main__":
    unittest.main()
