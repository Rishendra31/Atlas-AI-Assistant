import _bootstrap  # noqa: F401

import unittest

from prompt_control_panel import prompts


class PromptLoaderTests(unittest.TestCase):
    def test_versions_are_semantically_sorted(self) -> None:
        self.assertEqual(
            prompts.list_prompt_versions("general_chat"),
            ["v1.0.0", "v1.1.0"],
        )

    def test_missing_template_variable_is_readable(self) -> None:
        bundle = prompts.load_prompt_bundle("support_triage", "v1.1.0")
        with self.assertRaisesRegex(ValueError, "customer_message"):
            bundle.render()

    def test_each_task_prompt_has_an_explicit_pinned_version(self) -> None:
        self.assertEqual(
            prompts.PINNED_VERSIONS,
            {
                "general_chat": "v1.1.0",
                "expense_classifier": "v1.0.0",
                "support_triage": "v1.1.0",
                "receipt_extractor": "v1.0.0",
            },
        )

    def test_load_pinned_prompt_does_not_select_latest_at_runtime(self) -> None:
        bundle = prompts.load_pinned_prompt("support_triage")
        self.assertEqual(bundle.version, "v1.1.0")
        self.assertEqual(bundle.prompt_id, "support_triage")

    def test_unknown_prompt_has_no_implicit_fallback(self) -> None:
        with self.assertRaisesRegex(KeyError, "No pinned version"):
            prompts.load_pinned_prompt("unknown")

    def test_system_prompts_are_externalized_markdown(self) -> None:
        bundle = prompts.load_pinned_prompt("general_chat")
        self.assertIn("Role:", bundle.system)
        self.assertIn("Instruction:", bundle.system)
        self.assertGreater(len(bundle.system), 500)


if __name__ == "__main__":
    unittest.main()
