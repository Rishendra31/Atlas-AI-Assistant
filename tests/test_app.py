from __future__ import annotations

import hashlib
import os
import unittest
from unittest.mock import patch
from pathlib import Path

import _bootstrap  # noqa: F401
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

from prompt_control_panel import llm, prompts, workflows
from prompt_control_panel.orchestration import (
    DEFAULT_FEW_SHOT,
    bundle_for_workflow,
    examples_for_workflow,
    format_cost_totals,
    rollback_last_user_turn,
    run_traced_workflow,
    submission_block_reason,
    trace_stages_for_run,
)
from tests._bootstrap import ROOT


class StreamlitSmokeTests(unittest.TestCase):
    def test_app_renders_one_chat_page_without_tabs(self) -> None:
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
        self.assertEqual(at.exception, [])
        self.assertTrue(
            any("Prompt Engineering Chatbot" in title.value for title in at.title)
        )
        self.assertEqual(list(at.tabs), [])
        self.assertTrue(any(select.label == "User" for select in at.selectbox))
        self.assertTrue(any(select.label == "Task mode" for select in at.selectbox))

    def test_image_attach_label_is_present(self) -> None:
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
        self.assertEqual(at.exception, [])
        source = (ROOT / "src" / "prompt_control_panel" / "ui" / "chat.py").read_text(
            encoding="utf-8"
        )
        self.assertIn("Attach image", source)


class HelperTests(unittest.TestCase):
    def test_pinned_bundle_comes_from_workflow_prompt_id(self) -> None:
        bundle = bundle_for_workflow("support_triage")
        self.assertEqual(
            (bundle.prompt_id, bundle.version),
            ("support_triage", "v1.1.0"),
        )

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test", "ANTHROPIC_API_KEY": "test", "GROQ_API_KEY": "test"})
    def test_submission_blocked_for_image_in_expense_mode(self) -> None:
        reason = submission_block_reason(
            "expense_classifier",
            {"provider": "openai", "model": "gpt-5.6-luna"},
            image_bytes=b"png",
        )
        self.assertIn("General Chat", reason)

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test", "ANTHROPIC_API_KEY": "test", "GROQ_API_KEY": "test"})
    def test_submission_blocked_for_unsupported_structured(self) -> None:
        reason = submission_block_reason(
            "support_triage",
            {"provider": "groq", "model": "qwen/qwen3.8-27b"},
        )
        self.assertIn("structured output", reason.lower())

    def test_classifier_keeps_built_in_few_shot_examples(self) -> None:
        self.assertEqual(examples_for_workflow("expense_classifier"), DEFAULT_FEW_SHOT)
        self.assertEqual(examples_for_workflow("general_chat"), ())

    def test_failed_workflow_rollback_removes_orphan_user_turn(self) -> None:
        from unittest.mock import patch

        from prompt_control_panel import memory

        with patch("prompt_control_panel.memory.save_conversations"):
            state: dict = {}
            memory.ensure_state(state)
            conv_id = memory.create_conversation(state, "alice", "rollback test")
            memory.append_turn(state, "alice", conv_id, "user", "classify this expense")
            rollback_last_user_turn(state, "alice", conv_id)
        self.assertEqual(memory.turns(state, "alice", conv_id), [])

    def test_format_cost_totals_reflects_new_receipt_immediately(self) -> None:
        first = llm.make_receipt("openai", "gpt-5.6-luna", AIMessage(content="hi"))
        second = llm.make_receipt("openai", "gpt-5.6-luna", AIMessage(content="again"))
        text = format_cost_totals([first], [first, second])
        self.assertIn("Session estimated total:", text)

    def test_run_traced_workflow_preserves_trimmed_count(self) -> None:
        trace_meta: list[dict] = []

        def _emit(stage, *, run_id, metadata=None, **_kw):
            if stage == "context.trimmed" and metadata:
                trace_meta.append(metadata)

        bundle = prompts.load_prompt_bundle("general_chat", "v1.0.0")
        _result, receipt, _elapsed = run_traced_workflow(
            workflow_key="general_chat",
            bundle=bundle,
            text="hello",
            model_settings={
                "provider": "openai",
                "model": "gpt-5.6-luna",
                "temperature": 0.7,
                "max_tokens": 512,
                "timeout": 30,
                "max_retries": 0,
                "reasoning_effort": None,
            },
            advanced={"cache_enabled": False, "debug_content": False},
            emit=_emit,
            run_id="run-trim",
            base_meta={"workflow": "general_chat"},
            history=[AIMessage(content="prior")],
            trimmed_count=7,
            model_builder=lambda _s: GenericFakeChatModel(messages=iter([AIMessage(content="ok")])),
            text_runner=lambda *a, **k: workflows.WorkflowResult(
                display="ok",
                raw_message=AIMessage(content="ok"),
            ),
        )
        self.assertEqual(trace_meta[0]["trimmed_turns"], 7)
        self.assertEqual(receipt.trimmed_turns, 7)


class DocumentationTests(unittest.TestCase):
    def test_readme_covers_setup_and_implementation(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8").lower()

        for phrase in (
            "python -m pip install -e",
            "metadata rather than full prompt",
            "conversations.json",
            "estimated model cost",
            "image",
            "prompts/",
            "execution tracing",
            "structured outputs",
        ):
            self.assertIn(phrase, readme)

    def test_readme_is_independent_of_course_material(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8").lower()

        for phrase in ("module 02", "module 03", "project_tooling.md"):
            self.assertNotIn(phrase, readme)


class ProjectShapeTests(unittest.TestCase):
    def test_src_package_layout(self) -> None:
        package = ROOT / "src" / "prompt_control_panel"
        for name in (
            "config.py",
            "llm.py",
            "prompts.py",
            "memory.py",
            "workflows.py",
            "tracing.py",
            "orchestration.py",
            "main.py",
        ):
            self.assertTrue((package / name).exists(), name)
        self.assertTrue((package / "ui" / "chat.py").exists())

    def test_root_shim_app_still_runs_streamlit(self) -> None:
        text = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn("prompt_control_panel.main", text)

    def test_prompts_live_at_project_root(self) -> None:
        self.assertTrue((ROOT / "prompts" / "general_chat" / "v1.1.0" / "system.md").exists())

    def test_vision_sample_assets_are_available(self) -> None:
        assets = ROOT / "data" / "assets"
        for name in (
            "sample_checkout_error_screenshot.png",
            "sample_freshbasket_receipt.png",
        ):
            path = assets / name
            self.assertTrue(path.exists(), name)
            self.assertGreater(path.stat().st_size, 1000, name)

    def test_project_tooling_doc_exists(self) -> None:
        doc = ROOT / "docs" / "PROJECT_TOOLING.md"
        self.assertTrue(doc.exists())
        text = doc.read_text(encoding="utf-8")
        self.assertIn("pyproject.toml", text)
        self.assertIn("Makefile", text)
        self.assertIn("packaging.python.org", text)

    def test_api_reference_doc_exists(self) -> None:
        doc = ROOT / "docs" / "API_REFERENCE.md"
        self.assertTrue(doc.exists())
        text = doc.read_text(encoding="utf-8")
        self.assertIn("model_settings", text)
        self.assertIn("trimmed_messages", text)

    def test_system_schematic_doc_exists(self) -> None:
        doc = ROOT / "docs" / "SYSTEM_SCHEMATIC.md"
        self.assertTrue(doc.exists())
        text = doc.read_text(encoding="utf-8")
        self.assertIn("flowchart", text)
        self.assertIn("sequenceDiagram", text)
        self.assertIn("prompts/", text)
        self.assertIn("submission_block_reason", text)

    def test_original_module_02_files_remain_unchanged(self) -> None:
        original = ROOT.parents[1] / "Module_02" / "capstone_llm_control_panel"
        if not original.exists():
            self.skipTest("Original Module_02 project is not available")
        expected = {
            "app.py": "4d5a896684ddeb57a9160f3db57d52a1c66615f181385e26c4d7fb2d8395e4f6",
            "config.py": "d966339876e83b2a37b6544caa7a3eec63014e23e1269fc447ef9688d7a3768b",
            "llm.py": "fe5c038e769741847b8b96d762b2ed209393d26cb624fcb132e8f5360deab9ce",
            "requirements.txt": "eaa84f6fe710f72a2f0125b1e2b51db50defc600d0d26a2c5fadfe22c7b9a834",
            ".env.example": "631fd9aab23193e2e4550a901387991cfb76f699110a0dddde705775f78148dd",
        }
        for name, digest in expected.items():
            actual = hashlib.sha256((original / name).read_bytes()).hexdigest()
            self.assertEqual(actual, digest, name)


if __name__ == "__main__":
    unittest.main()
