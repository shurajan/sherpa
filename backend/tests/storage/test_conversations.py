"""Тесты названий диалогов. База не нужна."""
import unittest

from sherpa.errors import ProjectError
from sherpa.storage import conversations


class TitleFromTests(unittest.TestCase):
    def test_short_question_is_the_title(self):
        self.assertEqual(conversations.title_from("  Где хранятся\nключи? "), "Где хранятся ключи?")

    def test_long_question_is_cut_at_a_word(self):
        question = "Какие квалификационные требования предъявляются к руководителю оператора обмена цифровых валют?"
        title = conversations.title_from(question)
        self.assertLessEqual(len(title), conversations.TITLE_MAX + 1)
        self.assertTrue(title.endswith("…"))
        self.assertTrue(question.startswith(title[:-1]))
        self.assertEqual(question[len(title) - 1], " ")      # обрезано по границе слова

    def test_one_long_word_is_cut_hard(self):
        title = conversations.title_from("я" * 200)
        self.assertEqual(title, "я" * conversations.TITLE_MAX + "…")

    def test_clean_title(self):
        self.assertEqual(conversations.clean_title("  Лимиты   переводов \n"), "Лимиты переводов")
        with self.assertRaises(ProjectError):
            conversations.clean_title("   ")


if __name__ == "__main__":
    unittest.main()
