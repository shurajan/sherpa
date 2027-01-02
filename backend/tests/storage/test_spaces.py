"""Тесты названий пространств. База не нужна."""
import unittest

from sherpa.errors import SpaceError
from sherpa.storage import spaces


class TitleTests(unittest.TestCase):
    def test_clean_title(self):
        self.assertEqual(spaces.clean_title("  Цифровые   валюты \n"), "Цифровые валюты")
        with self.assertRaises(SpaceError):
            spaces.clean_title("   ")


if __name__ == "__main__":
    unittest.main()
