import _bootstrap  # noqa: F401

import unittest
from types import SimpleNamespace

from prompt_control_panel import llm


class ReceiptTests(unittest.TestCase):
    def test_make_receipt_extracts_cache_metadata_and_cost(self) -> None:
        message = SimpleNamespace(
            content="done",
            usage_metadata={
                "input_tokens": 1200,
                "output_tokens": 100,
                "input_token_details": {"cache_read": 800, "cache_creation": 0},
                "output_token_details": {"reasoning": 20},
            },
            response_metadata={},
        )
        receipt = llm.make_receipt(
            "openai",
            "gpt-5.6-luna",
            message,
            elapsed_seconds=0.75,
            prompt_id="general_chat",
            prompt_version="v1.1.0",
            retained_turns=4,
            trimmed_turns=2,
        )
        self.assertEqual(receipt.cached_input_tokens, 800)
        self.assertEqual(receipt.cache_write_tokens, 0)
        self.assertEqual(receipt.reasoning_tokens, 20)
        self.assertEqual(receipt.prompt_version, "v1.1.0")
        self.assertGreater(receipt.estimated_cost, 0)

    def test_receipt_lines_include_task_mode_and_delivery(self) -> None:
        message = SimpleNamespace(
            content="done",
            usage_metadata={"input_tokens": 10, "output_tokens": 5},
            response_metadata={},
        )
        receipt = llm.make_receipt(
            "openai",
            "gpt-5.6-luna",
            message,
            task_mode="general_chat",
            delivery_mode="stream",
        )
        lines = receipt.as_lines()
        self.assertIn("task mode         : general_chat", lines)
        self.assertIn("delivery          : stream", lines)

    def test_compare_receipt_defaults_to_invoke_delivery(self) -> None:
        message = SimpleNamespace(
            content="done",
            usage_metadata={"input_tokens": 10, "output_tokens": 5},
            response_metadata={},
        )
        receipt = llm.make_receipt(
            "openai",
            "gpt-5.6-luna",
            message,
            task_mode="support_triage",
        )
        self.assertEqual(receipt.delivery_mode, "invoke")
        self.assertIn("delivery          : invoke", receipt.as_lines())

    def test_missing_usage_fields_stay_unavailable(self) -> None:
        message = SimpleNamespace(content="done", usage_metadata={}, response_metadata={})
        receipt = llm.make_receipt(
            "openai",
            "gpt-5.6-luna",
            message,
            elapsed_seconds=0.5,
            prompt_id="general_chat",
            prompt_version="v1.0.0",
            retained_turns=1,
            trimmed_turns=0,
        )
        self.assertIsNone(receipt.input_tokens)
        self.assertIsNone(receipt.estimated_cost)
        lines = receipt.as_lines()
        self.assertIn("input tokens      : unavailable", lines)
        self.assertIn("estimated cost    : unavailable", lines)

    def test_cache_aware_cost_uses_cached_in_for_reads_only(self) -> None:
        message = SimpleNamespace(
            content="done",
            usage_metadata={
                "input_tokens": 1200,
                "output_tokens": 100,
                "input_token_details": {"cache_read": 800, "cache_creation": 0},
            },
            response_metadata={},
        )
        receipt = llm.make_receipt(
            "openai",
            "gpt-5.6-luna",
            message,
            elapsed_seconds=0.75,
            prompt_id="general_chat",
            prompt_version="v1.1.0",
            retained_turns=4,
            trimmed_turns=2,
        )
        expected = (400 * 0.20 + 800 * 0.10 + 100 * 1.20) / 1_000_000
        self.assertAlmostEqual(receipt.estimated_cost, expected)

    def test_sum_receipts_skips_unknown_costs(self) -> None:
        known = llm.Receipt(
            provider="openai",
            model="gpt-5.6-luna",
            prompt_id="general_chat",
            prompt_version="v1.0.0",
            input_tokens=100,
            output_tokens=50,
            reasoning_tokens=None,
            cached_input_tokens=None,
            cache_write_tokens=None,
            estimated_cost=0.000050,
            elapsed_seconds=0.5,
            retained_turns=1,
            trimmed_turns=0,
        )
        unknown = llm.Receipt(
            provider="openai",
            model="gpt-5.6-luna",
            prompt_id="general_chat",
            prompt_version="v1.0.0",
            input_tokens=None,
            output_tokens=None,
            reasoning_tokens=None,
            cached_input_tokens=None,
            cache_write_tokens=None,
            estimated_cost=None,
            elapsed_seconds=0.5,
            retained_turns=1,
            trimmed_turns=0,
        )
        total, unknown_count = llm.sum_receipts([known, unknown, known])
        self.assertAlmostEqual(total, 0.000100)
        self.assertEqual(unknown_count, 1)


class CacheInvokeTests(unittest.TestCase):
    def test_unsupported_provider_returns_empty_kwargs(self) -> None:
        self.assertEqual(
            llm.cache_invoke_kwargs(
                "groq", "openai/gpt-oss-20b", True, "general_chat:v1.0.0"
            ),
            {},
        )

    def test_disabled_cache_returns_empty_kwargs(self) -> None:
        self.assertEqual(
            llm.cache_invoke_kwargs(
                "openai", "gpt-5.6-luna", False, "general_chat:v1.0.0"
            ),
            {},
        )

    def test_supported_model_returns_explicit_cache_kwargs(self) -> None:
        self.assertEqual(
            llm.cache_invoke_kwargs(
                "openai", "gpt-5.6-luna", True, "general_chat:v1.0.0"
            ),
            {
                "prompt_cache_key": "general_chat:v1.0.0",
                "prompt_cache_options": {"mode": "explicit"},
            },
        )


class MessageExtractionTests(unittest.TestCase):
    def test_message_text_from_string_content(self) -> None:
        message = SimpleNamespace(content="hello")
        self.assertEqual(llm.message_text(message), "hello")

    def test_message_reasoning_empty_when_unavailable(self) -> None:
        message = SimpleNamespace(content="hello")
        self.assertEqual(llm.message_reasoning(message), "")


if __name__ == "__main__":
    unittest.main()
