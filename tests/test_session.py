import _bootstrap  # noqa: F401

import unittest
from unittest.mock import patch

from prompt_control_panel import memory


class ConversationIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._persist_patch = patch("prompt_control_panel.memory.save_conversations")
        self._persist_patch.start()

    def tearDown(self) -> None:
        self._persist_patch.stop()

    def test_new_conversations_start_empty_and_do_not_share_turns(self) -> None:
        state: dict = {}
        memory.ensure_state(state)
        first = memory.create_conversation(state, "balaji", "Chat 1")
        second = memory.create_conversation(state, "balaji", "Chat 2")
        memory.append_turn(state, "balaji", first, "user", "Only in chat 1")
        self.assertEqual(memory.turns(state, "balaji", second), [])
        self.assertEqual(len(memory.turns(state, "balaji", first)), 1)


class AttachmentClearLogicTests(unittest.TestCase):
    def test_clear_pending_attachment_resets_staging_and_uploader_nonce(self) -> None:
        state = {"capstone_uploader_nonce": 2, "capstone_pending_image": {"bytes": b"x"}}

        class FakeSessionState(dict):
            def __getattr__(self, name):
                return self[name]

            def __setattr__(self, name, value):
                self[name] = value

        fake = FakeSessionState(state)
        import streamlit as st
        original = st.session_state
        try:
            st.session_state = fake  # type: ignore[misc]
            from prompt_control_panel.ui.session import clear_pending_attachment

            clear_pending_attachment()
        finally:
            st.session_state = original  # type: ignore[misc]

        self.assertIsNone(fake["capstone_pending_image"])
        self.assertEqual(fake["capstone_uploader_nonce"], 3)


if __name__ == "__main__":
    unittest.main()
