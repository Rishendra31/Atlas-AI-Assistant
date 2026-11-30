"""Matrix tests: every registry model × reasoning on/off → valid invoke kwargs."""

from __future__ import annotations

import _bootstrap  # noqa: F401

import unittest
from unittest.mock import patch

from prompt_control_panel import config, llm


REASONING_EFFORTS = (None, "low", "medium", "high")


class ModelKwargsMatrixTests(unittest.TestCase):
    def test_every_registry_model_has_explicit_temperature_flag(self) -> None:
        for provider in config.providers():
            for model in config.models(provider):
                entry = config.info(provider, model)
                self.assertIn("temperature", entry, f"{provider}/{model}")
                self.assertIsInstance(entry["temperature"], bool, f"{provider}/{model}")

    def test_temperature_never_sent_for_no_temperature_models(self) -> None:
        for provider in config.providers():
            for model in config.models(provider):
                if config.supports(provider, model, "temperature"):
                    continue
                for effort in REASONING_EFFORTS:
                    kwargs = llm.model_kwargs(
                        provider,
                        model,
                        temperature=0.7,
                        reasoning_effort=effort,
                    )
                    self.assertNotIn(
                        "temperature",
                        kwargs,
                        f"{provider}/{model} effort={effort}",
                    )

    def test_reasoning_effort_only_when_model_supports_it(self) -> None:
        for provider in config.providers():
            for model in config.models(provider):
                for effort in ("low", "medium", "high"):
                    kwargs = llm.model_kwargs(
                        provider,
                        model,
                        reasoning_effort=effort,
                    )
                    if config.is_reasoning(provider, model):
                        self.assertEqual(kwargs.get("reasoning_effort"), effort)
                    else:
                        self.assertNotIn("reasoning_effort", kwargs)
                        self.assertEqual(kwargs.get("temperature"), 0.7)

    def test_openai_reasoning_on_omits_temperature(self) -> None:
        for model in config.models("openai"):
            kwargs = llm.model_kwargs(
                "openai",
                model,
                temperature=0.4,
                reasoning_effort="medium",
            )
            self.assertEqual(kwargs["reasoning_effort"], "medium")
            self.assertNotIn("temperature", kwargs)
            self.assertTrue(kwargs["stream_usage"])

    def test_openai_reasoning_off_includes_temperature(self) -> None:
        for model in config.models("openai"):
            kwargs = llm.model_kwargs("openai", model, temperature=0.4)
            self.assertEqual(kwargs["temperature"], 0.4)
            self.assertNotIn("reasoning_effort", kwargs)

    def test_anthropic_opus5_never_includes_temperature(self) -> None:
        for effort in REASONING_EFFORTS:
            kwargs = llm.model_kwargs(
                "anthropic",
                "claude-opus-5",
                temperature=0.7,
                reasoning_effort=effort,
            )
            self.assertNotIn("temperature", kwargs)
            if effort:
                self.assertEqual(kwargs["reasoning_effort"], effort)

    def test_anthropic_haiku_uses_temperature_not_effort(self) -> None:
        kwargs = llm.model_kwargs(
            "anthropic",
            "claude-haiku-4-5-20251001",
            temperature=0.2,
            reasoning_effort="high",
        )
        self.assertEqual(kwargs["temperature"], 0.2)
        self.assertNotIn("reasoning_effort", kwargs)

    def test_groq_always_uses_temperature(self) -> None:
        for model in config.models("groq"):
            kwargs = llm.model_kwargs("groq", model, temperature=0.5)
            self.assertEqual(kwargs["temperature"], 0.5)
            self.assertNotIn("reasoning_effort", kwargs)

    def test_submission_blocks_haiku_structured_workflows(self) -> None:
        from prompt_control_panel.orchestration import submission_block_reason

        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test"}):
            reason = submission_block_reason(
                "support_triage",
                {"provider": "anthropic", "model": "claude-haiku-4-5-20251001"},
            )
        self.assertIn("structured output", reason.lower())

    def test_init_chat_model_omits_temperature_for_opus5(self) -> None:
        """init_chat_model puts stray kwargs in extra_body — never pass temperature."""
        from langchain.chat_models import init_chat_model

        kwargs = llm.model_kwargs(
            "anthropic",
            "claude-opus-5",
            temperature=0.7,
            reasoning_effort=None,
        )
        model = init_chat_model("anthropic:claude-opus-5", **kwargs)
        payload = model._get_request_payload([("user", "ping")])
        extra = payload.get("extra_body") or {}
        self.assertNotIn("temperature", extra)
        self.assertIsNone(payload.get("temperature"))


class WorkflowGateMatrixTests(unittest.TestCase):
    """Every workflow × model: gate reasons match registry capabilities."""

    WORKFLOWS = (
        "general_chat",
        "expense_classifier",
        "support_triage",
        "receipt_extractor",
    )

    @patch.dict("os.environ", {"OPENAI_API_KEY": "x", "ANTHROPIC_API_KEY": "x", "GROQ_API_KEY": "x"})
    def test_structured_workflows_block_groq(self) -> None:
        from prompt_control_panel.orchestration import submission_block_reason

        reason = submission_block_reason(
            "support_triage",
            {"provider": "groq", "model": "qwen/qwen3.8-27b"},
        )
        self.assertIn("structured", reason.lower())

        reason = submission_block_reason(
            "receipt_extractor",
            {"provider": "groq", "model": "qwen/qwen3.8-27b"},
        )
        self.assertIn("vision", reason.lower())

    @patch.dict("os.environ", {"OPENAI_API_KEY": "x", "ANTHROPIC_API_KEY": "x", "GROQ_API_KEY": "x"})
    def test_receipt_blocks_without_image(self) -> None:
        from prompt_control_panel.orchestration import submission_block_reason

        reason = submission_block_reason(
            "receipt_extractor",
            {"provider": "openai", "model": "gpt-5.6-luna"},
        )
        self.assertIn("attach an image", reason.lower())

    @patch.dict("os.environ", {"OPENAI_API_KEY": "x", "ANTHROPIC_API_KEY": "x", "GROQ_API_KEY": "x"})
    def test_general_chat_open_with_all_models(self) -> None:
        from prompt_control_panel.orchestration import submission_block_reason

        for provider in config.providers():
            for model in config.models(provider):
                reason = submission_block_reason(
                    "general_chat",
                    {"provider": provider, "model": model},
                )
                self.assertIsNone(reason, f"{provider}/{model}")


if __name__ == "__main__":
    unittest.main()
