import _bootstrap  # noqa: F401

import base64
import sys
import unittest

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableLambda
from pydantic import ValidationError

from prompt_control_panel import prompts, workflows


def _structured_result(*, parsed, raw: AIMessage | None = None, parsing_error=None):
    return {
        "parsed": parsed,
        "raw": raw or AIMessage(content="{}"),
        "parsing_error": parsing_error,
    }


def make_structured_runner(*, parsed, raw: AIMessage | None = None, parsing_error=None):
    payload = _structured_result(parsed=parsed, raw=raw, parsing_error=parsing_error)
    return RunnableLambda(lambda _input: payload)


class FakeChatModel:
    def __init__(
        self,
        *,
        response: AIMessage | None = None,
        structured_runner=None,
    ) -> None:
        self.response = response or AIMessage(content="classified: travel")
        self.structured_runner = structured_runner
        self.structured_calls: list[dict] = []

    def invoke(self, _input, **_kwargs):
        return self.response

    def with_structured_output(self, schema, **kwargs):
        self.structured_calls.append({"schema": schema, **kwargs})
        if self.structured_runner is None:
            raise AssertionError("structured_runner was not configured")
        return self.structured_runner


class SchemaTests(unittest.TestCase):
    def test_support_ticket_rejects_extra_fields(self) -> None:
        with self.assertRaises(ValidationError):
            workflows.SupportTicket.model_validate({
                "category": "billing",
                "priority": "high",
                "summary": "Duplicate charge",
                "next_action": "Verify settlement IDs",
                "invented": True,
            })


class WorkflowRegistryTests(unittest.TestCase):
    def test_all_four_modes_are_present(self) -> None:
        self.assertEqual(
            set(workflows.WORKFLOWS),
            {"general_chat", "expense_classifier", "support_triage", "receipt_extractor"},
        )

    def test_image_supported_workflows(self) -> None:
        self.assertEqual(
            workflows.IMAGE_SUPPORTED_WORKFLOWS,
            frozenset({"general_chat", "receipt_extractor"}),
        )


class VisionMessageTests(unittest.TestCase):
    def test_vision_message_contains_data_url(self) -> None:
        message = workflows.build_vision_message(
            b"png-bytes", "image/png", "Extract the receipt"
        )
        self.assertIsInstance(message, HumanMessage)
        image_block = message.content[1]
        self.assertTrue(
            image_block["image_url"]["url"].startswith("data:image/png;base64,")
        )
        encoded = image_block["image_url"]["url"].split(",", 1)[1]
        self.assertEqual(base64.b64decode(encoded), b"png-bytes")


class TextWorkflowTests(unittest.TestCase):
    def test_general_chat_returns_message_text(self) -> None:
        bundle = prompts.load_prompt_bundle("general_chat", "v1.0.0")
        model = GenericFakeChatModel(messages=iter([AIMessage(content="Hello there")]))
        result = workflows.run_text_workflow(
            model,
            "general_chat",
            bundle,
            "Hi",
            history=[HumanMessage(content="Earlier"), AIMessage(content="Sure")],
        )
        self.assertEqual(result.display, "Hello there")

    def test_general_chat_with_image_uses_multimodal_invoke(self) -> None:
        bundle = prompts.load_prompt_bundle("general_chat", "v1.1.0")
        model = GenericFakeChatModel(messages=iter([AIMessage(content="I see a receipt")]))
        result = workflows.run_text_workflow(
            model,
            "general_chat",
            bundle,
            "What is this?",
            image_bytes=b"png-bytes",
            mime_type="image/png",
        )
        self.assertEqual(result.display, "I see a receipt")

    def test_support_triage_returns_validated_ticket(self) -> None:
        bundle = prompts.load_prompt_bundle("support_triage", "v1.0.0")
        ticket = workflows.SupportTicket(
            category="billing",
            priority="high",
            summary="Duplicate charge",
            next_action="Verify settlement IDs",
        )
        raw = AIMessage(content=ticket.model_dump_json())
        model = FakeChatModel(
            structured_runner=make_structured_runner(parsed=ticket, raw=raw),
        )
        result = workflows.run_text_workflow(
            model,
            "support_triage",
            bundle,
            "I was charged twice",
        )
        self.assertIsInstance(result.parsed, workflows.SupportTicket)


class VisionWorkflowTests(unittest.TestCase):
    def test_vision_workflow_is_capability_gated(self) -> None:
        bundle = prompts.load_prompt_bundle("receipt_extractor", "v1.0.0")
        model = FakeChatModel()
        with self.assertRaisesRegex(ValueError, "vision"):
            workflows.run_vision_workflow(
                model,
                bundle,
                provider="groq",
                model_name="qwen/qwen3.8-27b",
                image_bytes=b"png-bytes",
                mime_type="image/png",
                instruction="Extract fields",
            )

    def test_anthropic_models_support_vision_in_registry(self) -> None:
        from prompt_control_panel import config

        for model in config.models("anthropic"):
            self.assertTrue(
                config.supports("anthropic", model, "vision"),
                model,
            )


if __name__ == "__main__":
    unittest.main()
