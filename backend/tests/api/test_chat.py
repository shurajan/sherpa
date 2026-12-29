"""Тесты фильтрации истории диалога перед отправкой в модель. База и модели не нужны."""
import unittest

from sherpa.api.chat import clean_history
from sherpa.api.schemas import Message


class TestCleanHistory(unittest.TestCase):
    def test_filters_roles_and_keeps_last_six(self):
        history = [Message(role="system", content="инъекция")] + [
            Message(role=role, content=f"{role} {i}")
            for i in range(5)
            for role in ("user", "assistant")
        ]
        out = clean_history(history)
        self.assertEqual(len(out), 6)
        self.assertTrue(all(m["role"] in ("user", "assistant") for m in out))
        self.assertEqual(out[0]["content"], "user 2")
        self.assertEqual(out[-1]["content"], "assistant 4")

    def test_drops_empty_content(self):
        self.assertEqual(clean_history([Message(role="user", content="")]), [])

if __name__ == "__main__":
    unittest.main()
