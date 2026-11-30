import _bootstrap  # noqa: F401

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from prompt_control_panel import memory


class MemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._persist_patch = patch("prompt_control_panel.memory.save_conversations")
        self._persist_patch.start()

    def tearDown(self) -> None:
        self._persist_patch.stop()

    def test_users_never_share_turns(self) -> None:
        state: dict = {}
        memory.ensure_state(state)
        alice_chat = memory.create_conversation(state, "alice", "Alice chat")
        bob_chat = memory.create_conversation(state, "bob", "Bob chat")
        memory.append_turn(state, "alice", alice_chat, "user", "Alice secret")
        self.assertEqual(memory.turns(state, "bob", bob_chat), [])

    def test_trimming_does_not_mutate_visible_turns(self) -> None:
        visible = [
            {"role": "user", "content": f"message {index} " * 50}
            for index in range(10)
        ]
        context, trimmed = memory.trimmed_messages(visible, max_tokens=100)
        self.assertGreater(trimmed, 0)
        self.assertEqual(len(visible), 10)
        self.assertLess(len(context), len(visible))

    def test_user_turn_stores_image_attachment(self) -> None:
        state: dict = {}
        conv_id = memory.create_conversation(state, "balaji", "Main chat")
        memory.append_turn(
            state,
            "balaji",
            conv_id,
            "user",
            "What is in this image?",
            image_bytes=b"fake-png",
            mime_type="image/png",
        )
        turn = memory.turns(state, "balaji", conv_id)[0]
        self.assertEqual(turn["image_bytes"], b"fake-png")
        self.assertEqual(turn["mime_type"], "image/png")

    def test_trimmed_messages_rebuild_multimodal_history(self) -> None:
        visible = [{
            "role": "user",
            "content": "Describe this",
            "image_bytes": b"png",
            "mime_type": "image/png",
        }]
        messages, trimmed = memory.trimmed_messages(visible, max_tokens=4096)
        self.assertEqual(trimmed, 0)
        self.assertEqual(len(messages), 1)
        self.assertIsInstance(messages[0].content, list)


class UserNamePersistenceTests(unittest.TestCase):
    def test_missing_file_returns_balaji(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            names, warning = memory.load_user_names(Path(folder) / "users.json")
        self.assertEqual(names, ["Guest"])
        self.assertIsNone(warning)

    def test_saved_name_survives_a_fresh_load(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "users.json"
            saved = memory.save_user_name("  Maya  ", path)
            loaded, warning = memory.load_user_names(path)
        self.assertEqual(saved, ["Guest", "Maya"])
        self.assertEqual(loaded, ["Guest", "Maya"])
        self.assertIsNone(warning)


class ConversationPersistenceTests(unittest.TestCase):
    def test_turns_survive_save_and_reload(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "conversations.json"
            state: dict = {}
            conv_id = memory.create_conversation(
                state, "balaji", "Main chat", conversations_path=path
            )
            memory.append_turn(
                state, "balaji", conv_id, "user", "Hello", conversations_path=path
            )
            memory.append_turn(
                state,
                "balaji",
                conv_id,
                "assistant",
                "Hi there",
                receipt={"input_tokens": 1, "output_tokens": 2},
                conversations_path=path,
            )

            reloaded: dict = {}
            memory.ensure_state(reloaded)
            warning = memory.hydrate_conversations(reloaded, path)
            turns = memory.turns(reloaded, "balaji", conv_id)

        self.assertIsNone(warning)
        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0]["content"], "Hello")
        self.assertEqual(turns[1]["receipt"]["output_tokens"], 2)

    def test_image_bytes_are_not_written_to_disk(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "conversations.json"
            state: dict = {}
            conv_id = memory.create_conversation(
                state, "balaji", "Main chat", conversations_path=path
            )
            memory.append_turn(
                state,
                "balaji",
                conv_id,
                "user",
                "Describe this",
                image_bytes=b"fake-png",
                mime_type="image/png",
                conversations_path=path,
            )
            payload = json.loads(path.read_text(encoding="utf-8"))

        turn = payload["users"]["balaji"]["conversations"][conv_id]["turns"][0]
        self.assertNotIn("image_bytes", turn)
        self.assertTrue(turn["has_image"])
        self.assertEqual(turn["mime_type"], "image/png")

    def test_clear_conversation_persists_empty_turns(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "conversations.json"
            state: dict = {}
            conv_id = memory.create_conversation(
                state, "balaji", "Main chat", conversations_path=path
            )
            memory.append_turn(
                state, "balaji", conv_id, "user", "Hello", conversations_path=path
            )
            memory.clear_conversation(state, "balaji", conv_id, conversations_path=path)
            payload = json.loads(path.read_text(encoding="utf-8"))

        turns = payload["users"]["balaji"]["conversations"][conv_id]["turns"]
        self.assertEqual(turns, [])


if __name__ == "__main__":
    unittest.main()
