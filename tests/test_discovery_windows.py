"""Unit tests for real contextWindow extraction, tool-call filtering, and secret-free cache."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agy_hub.discovery import extract_limits, refresh_models, sync_windows_only, write_windows_cache  # noqa: E402


class DiscoveryWindowsTests(unittest.TestCase):
    def test_extract_limits_across_router_shapes(self) -> None:
        self.assertEqual(extract_limits({"context_length": 1048576, "top_provider": {"max_completion_tokens": 65536}}), (1048576, 65536))
        self.assertEqual(extract_limits({"context_window": 104857}), (104857, None))
        self.assertEqual(extract_limits({"context_length": 160000, "max_output_tokens": 200000}), (160000, 40000))
        self.assertEqual(extract_limits({}), (None, None))

    def test_write_windows_cache_never_leaks_api_keys(self) -> None:
        cfg = {
            "providers": [
                {
                    "id": "openrouter",
                    "apiKey": "sk-or-v1-SUPER-SECRET-KEY-9999",
                    "models": [
                        {"id": "nvidia/nemotron-3.5-lightning:free", "name": "OR · nemotron 3.5 lightning", "alias": "or-nem", "contextWindow": 1000000, "maxOutput": 65536}
                    ],
                }
            ]
        }
        with tempfile.TemporaryDirectory() as td:
            out = write_windows_cache(cfg, target=Path(td) / "model_windows.json")
            raw = out.read_text(encoding="utf-8")
            self.assertNotIn("SUPER-SECRET", raw)
            parsed = json.loads(raw)
            self.assertEqual(parsed["models"]["or · nemotron 3.5 lightning"]["contextWindow"], 1000000)

    def test_sync_windows_only_updates_real_limits(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_p = Path(td) / "config.json"
            cache_p = Path(td) / "model_windows.json"
            cfg_p.write_text(json.dumps({
                "providers": [
                    {"id": "freellmapi", "models": [{"id": "llama-3.3-70b", "name": "Free · llama 3.3 70b", "alias": "free-llama", "contextWindow": 200000}]}
                ]
            }))

            def fake_fetch(url, _key):
                if "3001" in url:
                    return [{"id": "llama-3.3-70b", "context_window": 104857}]
                return []

            res = sync_windows_only(cfg_path=cfg_p, cache_target=cache_p, fetcher=fake_fetch)
            self.assertTrue(res["ok"])
            self.assertEqual(res["updated"], 1)
            updated = json.loads(cfg_p.read_text())
            self.assertEqual(updated["providers"][0]["models"][0]["contextWindow"], 104857)
            cache = json.loads(cache_p.read_text())
            self.assertEqual(cache["models"]["free · llama 3.3 70b"]["contextWindow"], 104857)

    def test_refresh_models_drops_failures_and_keeps_fast_passers(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cfg_p = Path(td) / "config.json"
            cache_p = Path(td) / "model_windows.json"
            cfg_p.write_text(json.dumps({
                "providers": [
                    {"id": "openrouter", "models": [{"id": "old:free", "name": "OR · old", "alias": "or-old", "contextWindow": 200000}]}
                ]
            }))

            def fake_fetch(url, _key):
                if "openrouter.ai" in url:
                    return [
                        {"id": "a/good:free", "context_length": 262144, "supported_parameters": ["tools"]},
                        {"id": "b/broken:free", "context_length": 128000, "supported_parameters": ["tools"]},
                    ]
                return []

            def fake_probe(_pid, mid):
                if mid == "a/good:free":
                    return True, 200, 420
                return False, 422, 900

            res = refresh_models(cap=5, cfg_path=cfg_p, cache_target=cache_p, fetcher=fake_fetch, probe=fake_probe)
            self.assertTrue(res["ok"])
            self.assertEqual(res["tested"], 2)
            self.assertEqual(res["passed"], 1)
            self.assertEqual(res["failuresByCode"], {"422": 1})
            kept = json.loads(cfg_p.read_text())["providers"][0]["models"]
            self.assertEqual(len(kept), 1)
            self.assertEqual(kept[0]["id"], "a/good:free")
            self.assertEqual(kept[0]["contextWindow"], 262144)


if __name__ == "__main__":
    unittest.main()
