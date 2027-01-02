"""Тесты чата: контекст модели из прошлых ходов диалога. База и модели не нужны."""
import unittest

from sherpa.api.chat import history_messages, source_ids


def turn(question: str, answer: str, sources: list[int] | None = None) -> dict:
    """Ход диалога в том виде, в каком его отдаёт storage.conversations.turns."""
    return {"question": question, "answer": answer, "sources": [{"id": i} for i in sources or []]}


class TestHistoryMessages(unittest.TestCase):
    def test_question_and_answer_per_turn(self):
        out = history_messages([turn("в 1", "о 1", [5]), turn("в 2", "о 2")])
        self.assertEqual(out, [
            {"role": "user", "content": "в 1"}, {"role": "assistant", "content": "о 1"},
            {"role": "user", "content": "в 2"}, {"role": "assistant", "content": "о 2"},
        ])

    def test_empty(self):
        self.assertEqual(history_messages([]), [])


class TestSourceIds(unittest.TestCase):
    def test_in_order_without_repeats(self):
        self.assertEqual(source_ids([turn("в", "о", [7, 5]), turn("в", "о"), turn("в", "о", [5, 9])]), [7, 5, 9])

    def test_turn_saved_before_sources_were_stored(self):
        self.assertEqual(source_ids([{"question": "в", "answer": "о", "sources": None}]), [])


if __name__ == "__main__":
    unittest.main()
