"""Тесты фильтрации истории диалога перед отправкой в модель. База и модели не нужны."""
import unittest
from contextlib import contextmanager
from unittest.mock import patch

from fastapi import HTTPException

from sherpa.api import chat
from sherpa.api.chat import clean_history, earlier_sources
from sherpa.api.schemas import Message, RateRequest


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

class TestEarlierSources(unittest.TestCase):
    def test_sources_of_visible_answers(self):
        history = [
            Message(role="assistant", content="старый ответ", sources=[1]),     # за пределами последних шести
            Message(role="user", content="в 1"),
            Message(role="assistant", content="о 1", sources=[5, 7]),
            Message(role="user", content="в 2", sources=[100]),                # у вопроса источников не бывает
            Message(role="assistant", content="о 2", sources=[7, 9]),
            Message(role="user", content="в 3"),
            Message(role="assistant", content="о 3"),
        ]
        self.assertEqual(earlier_sources(history), [5, 7, 9])

    def test_empty_history(self):
        self.assertEqual(earlier_sources([]), [])


@contextmanager
def no_db():
    yield object()


class TestRate(unittest.TestCase):
    def rate(self, body: dict, found: bool = True):
        with patch.object(chat, "db", no_db), \
                patch.object(chat.query_log, "rate", return_value=found) as rate, \
                patch.object(chat.query_log, "set_comment", return_value=True) as set_comment:
            chat.rate(RateRequest.model_validate(body))
        return rate, set_comment

    def test_vote_without_comment_keeps_saved_comment(self):
        rate, set_comment = self.rate({"log_id": 7, "rating": "incorrect"})
        self.assertEqual(rate.call_args.args[1:], (7, "incorrect"))
        set_comment.assert_not_called()

    def test_comment_is_saved_trimmed(self):
        _, set_comment = self.rate({"log_id": 7, "rating": "correct", "comment": "  не та редакция \n"})
        self.assertEqual(set_comment.call_args.args[1:], (7, "не та редакция"))

    def test_explicit_empty_comment_clears(self):
        for value in ("", "   ", None):
            with self.subTest(value=value):
                _, set_comment = self.rate({"log_id": 7, "rating": "correct", "comment": value})
                self.assertEqual(set_comment.call_args.args[1:], (7, None))

    def test_unknown_log_id(self):
        with self.assertRaises(HTTPException) as ctx:
            self.rate({"log_id": 7, "rating": "correct", "comment": "x"}, found=False)
        self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
