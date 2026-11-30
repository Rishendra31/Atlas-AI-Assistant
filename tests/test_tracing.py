import _bootstrap  # noqa: F401

import json
import tempfile
import unittest
from pathlib import Path

from prompt_control_panel import tracing


class TracingTests(unittest.TestCase):
    def test_metadata_only_is_the_default(self) -> None:
        event = tracing.make_event(
            "model.completed",
            run_id="run-1",
            metadata={"model": "gpt-5.6-luna"},
            content={"prompt": "private"},
        )
        self.assertNotIn("content", event)

    def test_debug_content_is_redacted(self) -> None:
        event = tracing.make_event(
            "model.completed",
            run_id="run-1",
            metadata={"authorization": "Bearer secret"},
            content={"prompt": "key sk-example123456789"},
            include_content=True,
            secrets=("secret",),
        )
        encoded = json.dumps(event)
        self.assertNotIn("secret", encoded)
        self.assertNotIn("sk-example123456789", encoded)

    def test_input_tokens_remain_visible_in_metadata(self) -> None:
        event = tracing.make_event(
            "receipt.calculated",
            run_id="run-1",
            metadata={"input_tokens": 128},
        )
        self.assertEqual(event["metadata"]["input_tokens"], 128)

    def test_access_token_field_is_redacted(self) -> None:
        event = tracing.make_event(
            "model.completed",
            run_id="run-1",
            metadata={"access_token": "eyJhbGciOiJIUzI1NiJ9"},
        )
        self.assertEqual(event["metadata"]["access_token"], "[REDACTED]")

    def test_jsonl_sink_appends_one_line_per_event(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "trace.jsonl"
            sink = tracing.JsonlTraceSink(path)
            sink.emit({"run_id": "1", "stage": "accepted"})
            sink.emit({"run_id": "1", "stage": "completed"})
            self.assertEqual(len(path.read_text().splitlines()), 2)


if __name__ == "__main__":
    unittest.main()
