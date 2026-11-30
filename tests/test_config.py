import _bootstrap  # noqa: F401

import unittest

from prompt_control_panel import config


class CapabilityTests(unittest.TestCase):
    def test_capabilities_are_explicit(self) -> None:
        self.assertTrue(config.supports("openai", "gpt-5.6-luna", "cache"))
        self.assertFalse(config.supports("groq", "openai/gpt-oss-20b", "cache"))
        with self.assertRaises(ValueError):
            config.supports("openai", "gpt-5.6-luna", "telepathy")

    def test_groq_registry_uses_current_free_model(self) -> None:
        self.assertIn("qwen/qwen3.8-27b", config.models("groq"))

    def test_anthropic_sonnet_and_opus_support_structured_output(self) -> None:
        for model in ("claude-sonnet-5", "claude-opus-5"):
            self.assertTrue(config.supports("anthropic", model, "structured"), model)

    def test_anthropic_haiku_does_not_support_structured_output(self) -> None:
        self.assertFalse(
            config.supports("anthropic", "claude-haiku-4-5-20251001", "structured")
        )

    def test_anthropic_opus_and_sonnet_reject_temperature(self) -> None:
        for model in ("claude-sonnet-5", "claude-opus-5"):
            self.assertFalse(config.supports("anthropic", model, "temperature"), model)

    def test_anthropic_haiku_accepts_temperature(self) -> None:
        self.assertTrue(
            config.supports("anthropic", "claude-haiku-4-5-20251001", "temperature")
        )


if __name__ == "__main__":
    unittest.main()
