"""Тесты чата: контекст модели из прошлых ходов диалога и вопрос владельцу. База и модели не нужны."""
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from fastapi import HTTPException

from sherpa.api import chat
from sherpa.api.chat import history_messages, source_ids
from sherpa.api.schemas import AskRequest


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


@contextmanager
def no_db():
    yield object()


class TestAskOwner(unittest.TestCase):
    """«Уточнить у владельца»: человек передаёт свой вопрос владельцам пространства."""

    def ask(self, body: dict, found: bool = True):
        with patch.object(chat, "db", no_db), patch.object(chat.query_log, "ask", return_value=found) as ask:
            chat.ask_owner(AskRequest.model_validate(body), user={"id": 3})
        return ask

    def test_text_is_saved_trimmed(self):
        ask = self.ask({"log_id": 7, "text": "  а для отдела продаж? \n"})
        self.assertEqual(ask.call_args.args[1:], (7, 3, "а для отдела продаж?"))

    def test_text_is_optional(self):
        for body in ({}, {"text": ""}, {"text": "   "}, {"text": None}):
            with self.subTest(body=body):
                self.assertEqual(self.ask({"log_id": 7, **body}).call_args.args[1:], (7, 3, None))

    def test_unknown_or_already_asked_question(self):
        with self.assertRaises(HTTPException) as ctx:
            self.ask({"log_id": 7, "text": "x"}, found=False)
        self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
