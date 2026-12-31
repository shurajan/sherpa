"""Тесты чата: контекст модели из прошлых ходов диалога и оценка ответа. База и модели не нужны."""
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

from sherpa.api import chat
from sherpa.api.chat import history_messages, source_ids
from sherpa.api.schemas import RateRequest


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


class TestRate(unittest.TestCase):
    def rate(self, body: dict, found: bool = True):
        with patch.object(chat, "db", no_db), \
                patch.object(chat.query_log, "rate", return_value=found) as rate, \
                patch.object(chat.query_log, "set_comment", return_value=found) as set_comment:
            chat.rate(RateRequest.model_validate(body), user={"id": 3})
        return rate, set_comment

    def test_vote_without_comment_keeps_saved_comment(self):
        rate, set_comment = self.rate({"log_id": 7, "rating": "incorrect"})
        self.assertEqual(rate.call_args.args[1:], (7, "incorrect", 3))
        set_comment.assert_not_called()

    def test_comment_is_saved_trimmed(self):
        _, set_comment = self.rate({"log_id": 7, "rating": "correct", "comment": "  не та редакция \n"})
        self.assertEqual(set_comment.call_args.args[1:], (7, "не та редакция", 3))

    def test_explicit_empty_comment_clears(self):
        for value in ("", "   ", None):
            with self.subTest(value=value):
                _, set_comment = self.rate({"log_id": 7, "rating": "correct", "comment": value})
                self.assertEqual(set_comment.call_args.args[1:], (7, None, 3))

    def test_comment_without_a_vote_leaves_the_rating_alone(self):
        rate, set_comment = self.rate({"log_id": 7, "comment": "не хватает приложения 2"})
        rate.assert_not_called()
        self.assertEqual(set_comment.call_args.args[1:], (7, "не хватает приложения 2", 3))

    def test_request_with_neither_vote_nor_comment_is_refused(self):
        with self.assertRaises(ValidationError):
            RateRequest.model_validate({"log_id": 7})

    def test_unknown_log_id(self):
        for body in ({"rating": "correct", "comment": "x"}, {"rating": "correct"}, {"comment": "x"}):
            with self.subTest(body=body), self.assertRaises(HTTPException) as ctx:
                self.rate({"log_id": 7, **body}, found=False)
            self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
