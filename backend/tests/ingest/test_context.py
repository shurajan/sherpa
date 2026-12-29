"""Тесты разбора файлов контекста команды: словарь и справка. База не нужна."""
import tempfile
import unittest
from pathlib import Path

from sherpa.errors import ProjectError
from sherpa.ingest import context


def glossary(text: str, encoding: str = "utf-8") -> list[dict]:
    return context.read_glossary(text.encode(encoding))


class ReadGlossaryTests(unittest.TestCase):
    def test_comma_separated(self):
        rows = glossary('term,synonyms,definition\nОЦВ,"обменник, оператор обмена",Оператор обмена цифровых валют\n')
        self.assertEqual(rows, [{"term": "ОЦВ", "synonyms": ["обменник", "оператор обмена"],
                                 "definition": "Оператор обмена цифровых валют"}])

    def test_excel_export_semicolons_and_cp1251(self):
        rows = glossary("Термин;Синонимы;Определение\r\nКрипта;крипто|ЦВ;Цифровая валюта\r\n", "cp1251")
        self.assertEqual(rows, [{"term": "Крипта", "synonyms": ["крипто", "ЦВ"], "definition": "Цифровая валюта"}])

    def test_utf8_with_bom(self):
        rows = context.read_glossary("term,definition\nОЦВ,оператор\n".encode("utf-8-sig"))
        self.assertEqual(rows[0]["term"], "ОЦВ")

    def test_synonyms_only_and_definition_only(self):
        rows = glossary("term,synonyms,definition\nКрипта,цифровая валюта,\nДепозитарий,,Хранит цифровые права\n")
        self.assertEqual([(r["synonyms"], r["definition"]) for r in rows],
                         [(["цифровая валюта"], ""), ([], "Хранит цифровые права")])

    def test_extra_columns_blank_lines_and_spaces_are_ignored(self):
        rows = glossary("owner,term,definition\n\nИванов,  ОЦВ  ,  оператор   обмена \n,,\n")
        self.assertEqual(rows, [{"term": "ОЦВ", "synonyms": [], "definition": "оператор обмена"}])

    def test_synonym_equal_to_term_and_repeats_are_dropped(self):
        rows = glossary("term,synonyms,definition\nОЦВ,оцв|обменник|обменник,оператор\n")
        self.assertEqual(rows[0]["synonyms"], ["обменник"])

    def test_missing_term_column(self):
        with self.assertRaises(ProjectError) as ctx:
            glossary("name,definition\nОЦВ,оператор\n")
        self.assertIn("term", str(ctx.exception))

    def test_only_term_column(self):
        with self.assertRaises(ProjectError):
            glossary("term\nОЦВ\n")

    def test_problems_are_reported_with_line_numbers_and_nothing_is_accepted(self):
        with self.assertRaises(ProjectError) as ctx:
            glossary("term,synonyms,definition\nОЦВ,,оператор\n,,без термина\nоцв,,повтор\nПустой,,\n")
        message = str(ctx.exception)
        self.assertIn("строка 3: не указан термин", message)
        self.assertIn("строка 4: термин «оцв» уже есть в строке 2", message)
        self.assertIn("строка 5", message)

    def test_many_problems_are_summarized(self):
        with self.assertRaises(ProjectError) as ctx:
            glossary("term,definition\n" + ",x\n" * 8)
        self.assertIn("и ещё 3", str(ctx.exception))

    def test_too_long_definition(self):
        with self.assertRaises(ProjectError):
            glossary("term,definition\nОЦВ," + "я" * (context.DEFINITION_MAX_CHARS + 1) + "\n")

    def test_empty_file_and_header_only(self):
        for text in ("", "\n\n", "term,definition\n"):
            with self.subTest(text=text), self.assertRaises(ProjectError):
                glossary(text)


class ReadNoteTests(unittest.TestCase):
    def note(self, name: str, raw: bytes) -> str:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / name
            path.write_bytes(raw)
            return context.read_note(path)

    def test_markdown(self):
        text = self.note("about.md", "# О команде\n\n\n\nМы — оператор обмена.  \n".encode())
        self.assertEqual(text, "# О команде\n\nМы — оператор обмена.")

    def test_cp1251_text(self):
        self.assertEqual(self.note("about.txt", "Мы — банк".encode("cp1251")), "Мы — банк")

    def test_unsupported_format(self):
        with self.assertRaises(ProjectError):
            self.note("about.csv", b"x")

    def test_empty(self):
        with self.assertRaises(ProjectError):
            self.note("about.md", b" \n ")

    def test_too_long_is_rejected_not_cut(self):
        with self.assertRaises(ProjectError) as ctx:
            self.note("about.md", ("я" * (context.NOTE_MAX_CHARS + 1)).encode())
        self.assertIn(str(context.NOTE_MAX_CHARS + 1), str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
