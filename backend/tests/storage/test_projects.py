"""Тесты названий проектов. База не нужна."""
import unittest

from sherpa.errors import ProjectError
from sherpa.storage import projects


class TitleTests(unittest.TestCase):
    def test_clean_title(self):
        self.assertEqual(projects.clean_title("  Цифровые   валюты \n"), "Цифровые валюты")
        with self.assertRaises(ProjectError):
            projects.clean_title("   ")


if __name__ == "__main__":
    unittest.main()
