"""Юнит-тесты конвертации RTF: кодировки и структура для нарезки. База и модели не нужны."""
import tempfile
import unittest
from pathlib import Path

from sherpa import chunker, convert

RTF_BODY = r"{\rtf1\ansi\deff0\f0\fs24 1.1. Первый пункт.\par 2.1. Второй пункт.\par}"


class RtfTests(unittest.TestCase):
    def _convert(self, data: bytes) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.rtf"
            path.write_bytes(data)
            return convert.to_markdown(path)

    def test_utf8_rtf_clauses(self):
        md = self._convert(RTF_BODY.encode("utf-8"))
        _, chunks = chunker.split(md)
        self.assertEqual([c.path for c in chunks],
                         ["Начало документа > п. 1.1", "Начало документа > п. 2.1"])

    def test_unicode_escapes(self):
        rtf = (r"{\rtf1\ansi\deff0\f0 1.1. "
               r"\u1055?\u1077?\u1088?\u1074?\u1099?\u1081? "
               r"\u1087?\u1091?\u1085?\u1082?\u1090?.\par}")
        md = self._convert(rtf.encode("ascii"))
        self.assertIn("Первый пункт.", md)

    def test_cp1251_fallback(self):
        md = self._convert(RTF_BODY.encode("cp1251"))
        self.assertIn("Первый пункт.", md)


if __name__ == "__main__":
    unittest.main()