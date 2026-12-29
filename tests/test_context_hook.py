"""Unit tests for dynamic per-model context-window PreInvocation hook."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from agy_hub.context_hook import (  # noqa: E402
    format_context_hud,
    format_window_label,
    handle_pre_invocation,
    read_transcript_metrics,
    window_limit_for_model,
)

SAMPLE_TABLE = {
    "free · llama 3.3 70b": 104_857,
    "free-llama-3.3-70b": 104_857,
    "free · free router": 160_000,
    "or · free": 200_000,
    "openrouter-free": 200_000,
    "or · flint v1.1": 262_144,
    "or · nemotron 3.5 lightning": 1_000_000,
    "openrouter-nvidia-nemotron-3.5-lightning:free": 1_000_000,
    "or · particle 1": 1_048_576,
}


class ContextHookTests(unittest.TestCase):
    def test_dynamic_windows_across_native_and_router_models(self) -> None:
        self.assertEqual(window_limit_for_model("gemini-4-neon-high", surface="antigravity", windows_table=SAMPLE_TABLE), 512_000)
        self.assertEqual(window_limit_for_model("gemini-4-carbon-high", surface="antigravity-cli", windows_table=SAMPLE_TABLE), 1_000_000)
        self.assertEqual(window_limit_for_model("claude-opus-5-5-medium", surface="antigravity", max_ctx_seen=325_000, windows_table=SAMPLE_TABLE), 512_000)
        self.assertEqual(window_limit_for_model("claude-sonnet-4-5", surface="antigravity", max_ctx_seen=50_000, windows_table=SAMPLE_TABLE), 200_000)
        self.assertEqual(window_limit_for_model("Free · llama 3.3 70b", surface="antigravity", windows_table=SAMPLE_TABLE), 104_857)
        self.assertEqual(window_limit_for_model("OR · free High", surface="antigravity", windows_table=SAMPLE_TABLE), 200_000)
        self.assertEqual(window_limit_for_model("byom/openrouter-nvidia-nemotron-3.5-lightning:free", surface="antigravity", windows_table=SAMPLE_TABLE), 1_000_000)
        self.assertEqual(format_window_label(104_857), "105k")
        self.assertEqual(format_window_label(1_048_576), "1M")

    def test_overflow_warning_on_switching_large_chat_to_small_router_model(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            brain = Path(td) / ".gemini" / "antigravity" / "brain" / "c1" / ".system_generated" / "logs"
            brain.mkdir(parents=True)
            tf = brain / "transcript.jsonl"
            tf.write_text(json.dumps({
                "type": "PLANNER_RESPONSE",
                "model": "claude-opus-5-5-medium",
                "input_tokens": 5_000,
                "cache_read_tokens": 320_000,
            }) + "\n", encoding="utf-8")

            m_llama = read_transcript_metrics(tf, model_fallback="Free · llama 3.3 70b", windows_table=SAMPLE_TABLE)
            hud, level = format_context_hud(m_llama)
            self.assertEqual(level, "overflow")
            self.assertIn("OVER MODEL WINDOW", hud)
            self.assertIn("105k", hud)

            m_nem = read_transcript_metrics(tf, model_fallback="OR · nemotron 3.5 lightning", windows_table=SAMPLE_TABLE)
            _, level_n = format_context_hud(m_nem)
            self.assertEqual(level_n, "silent")

            res = handle_pre_invocation(
                {
                    "invocationNum": 0,
                    "conversationId": "c1",
                    "transcriptPath": str(tf),
                    "modelName": "Free · llama 3.3 70b",
                    "lastUserInput": "continue",
                },
                windows_table=SAMPLE_TABLE,
                dedup_dir=Path(td),
                ignore_external_hook=True,
            )
            self.assertEqual(len(res["injectSteps"]), 1)
            self.assertNotIn("decision", res)
            self.assertIn("MODEL_HUB_OVER_WINDOW", res["injectSteps"][0]["systemMessage"]["systemMessage"])

            # Dedup prevents duplicate emission in same bucket
            res2 = handle_pre_invocation(
                {
                    "invocationNum": 0,
                    "conversationId": "c1",
                    "transcriptPath": str(tf),
                    "modelName": "Free · llama 3.3 70b",
                    "lastUserInput": "continue again",
                },
                windows_table=SAMPLE_TABLE,
                dedup_dir=Path(td),
                ignore_external_hook=True,
            )
            self.assertEqual(res2["injectSteps"], [])

    def test_compact_command_skipped_and_rotate80_uses_10pct_buckets(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            brain = Path(td) / ".gemini" / "antigravity" / "brain" / "c2" / ".system_generated" / "logs"
            brain.mkdir(parents=True)
            tf = brain / "transcript.jsonl"
            tf.write_text(
                json.dumps({
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini-4-neon-high",
                    "input_tokens": 2_942,
                    "cache_read_tokens": 430_000,
                }) + "\n",
                encoding="utf-8",
            )

            # /compact runs PreInvocation before CHECKPOINT — must not nag.
            res_compact = handle_pre_invocation(
                {
                    "invocationNum": 0,
                    "conversationId": "c2",
                    "transcriptPath": str(tf),
                    "modelName": "gemini-4-neon-high",
                    "lastUserInput": "/compact keep decisions",
                },
                windows_table=SAMPLE_TABLE,
                dedup_dir=Path(td),
                ignore_external_hook=True,
            )
            self.assertEqual(res_compact["injectSteps"], [])

            # 84.6% alerts once in the 80% bucket.
            res_84 = handle_pre_invocation(
                {
                    "invocationNum": 0,
                    "conversationId": "c2",
                    "transcriptPath": str(tf),
                    "modelName": "gemini-4-neon-high",
                    "lastUserInput": "next question",
                },
                windows_table=SAMPLE_TABLE,
                dedup_dir=Path(td),
                ignore_external_hook=True,
            )
            self.assertEqual(len(res_84["injectSteps"]), 1)

            # Stepping from 84.6% to 85.1% must stay inside the same 80% bucket.
            tf.write_text(
                tf.read_text(encoding="utf-8")
                + json.dumps({
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini-4-neon-high",
                    "input_tokens": 2_789,
                    "cache_read_tokens": 432_940,
                }) + "\n",
                encoding="utf-8",
            )
            res_85 = handle_pre_invocation(
                {
                    "invocationNum": 0,
                    "conversationId": "c2",
                    "transcriptPath": str(tf),
                    "modelName": "gemini-4-neon-high",
                    "lastUserInput": "one more",
                },
                windows_table=SAMPLE_TABLE,
                dedup_dir=Path(td),
                ignore_external_hook=True,
            )
            self.assertEqual(res_85["injectSteps"], [])

            # After CHECKPOINT, pr_count resets to count post-compact steps.
            tf.write_text(
                tf.read_text(encoding="utf-8")
                + json.dumps({"type": "CHECKPOINT", "input_tokens": 2_000, "cache_read_tokens": 435_000}) + "\n"
                + json.dumps({
                    "type": "PLANNER_RESPONSE",
                    "model": "gemini-4-neon-high",
                    "input_tokens": 10_000,
                    "cache_read_tokens": 33_000,
                }) + "\n",
                encoding="utf-8",
            )
            post = read_transcript_metrics(tf, model_fallback="gemini-4-neon-high", windows_table=SAMPLE_TABLE)
            self.assertEqual(post["compactions"], 1)
            self.assertEqual(post["pr_count"], 1)
            self.assertLess(post["pct"], 10.0)


if __name__ == "__main__":
    unittest.main()
