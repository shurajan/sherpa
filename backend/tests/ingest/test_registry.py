"""Тесты реестра без базы и моделей: имена файлов, разбор registry.csv, реквизиты документа."""
import unicodedata
import unittest
from datetime import date

from sherpa.errors import ProjectError
from sherpa.ingest import registry

REGISTRY = (
    "file,title,doc_type,issuer,number,edition_date\n"
    "law.md,Закон о примере,law,Парламент,1-ФЗ,2026-08-04\n"
    "bare.txt,,,,,\n"
)


class NameTests(unittest.TestCase):
    def test_strips_folders(self):
        self.assertEqual(registry.normalize_name("Проект/вложенная/закон.pdf"), "закон.pdf")
        self.assertEqual(registry.normalize_name("C:\\docs\\law.docx"), "law.docx")

    def test_unicode_form_is_unified(self):
        # macOS отдаёт «й» как «и» + отдельный знак краткости; в реестре она одним символом
        decomposed = unicodedata.normalize("NFD", "Перечень организаций.rtf")
        self.assertNotEqual(decomposed, "Перечень организаций.rtf")
        self.assertEqual(registry.normalize_name(decomposed), "Перечень организаций.rtf")


class RegistryTests(unittest.TestCase):
    def test_reads_rows_by_file_name(self):
        row = registry.read_registry(REGISTRY)["law.md"]
        self.assertEqual(row, {"title": "Закон о примере", "doc_type": "law", "issuer": "Парламент",
                               "number": "1-ФЗ", "edition_date": date(2026, 8, 4)})

    def test_empty_cells_become_defaults(self):
        row = registry.read_registry(REGISTRY)["bare.txt"]
        self.assertEqual(row, {"title": None, "doc_type": "unknown", "issuer": None,
                               "number": None, "edition_date": None})

    def test_file_name_is_normalized(self):
        decomposed = unicodedata.normalize("NFD", "Перечень организаций.rtf")
        rows = registry.read_registry(f"file,doc_type\nпапка/{decomposed},law\n")
        self.assertEqual(list(rows), ["Перечень организаций.rtf"])

    def test_requires_file_column(self):
        with self.assertRaises(ProjectError):
            registry.read_registry("name,title\na.md,Документ\n")

    def test_skips_rows_without_file(self):
        self.assertEqual(registry.read_registry("file,title\n,Без файла\n"), {})

    def test_rejects_unknown_type(self):
        with self.assertRaises(ProjectError) as ctx:
            registry.read_registry("file,doc_type\na.md,закон\n")
        self.assertIn("a.md", str(ctx.exception))

    def test_rejects_bad_date(self):
        with self.assertRaises(ProjectError) as ctx:
            registry.read_registry("file,edition_date\na.md,04.08.2026\n")
        self.assertIn("ГГГГ-ММ-ДД", str(ctx.exception))


class DescribeTests(unittest.TestCase):
    def test_registry_row_wins(self):
        doc = registry.describe("law.md", registry.read_registry(REGISTRY)["law.md"], "Заголовок из файла")
        self.assertEqual(doc["title"], "Закон о примере")
        self.assertEqual(doc["doc_type"], "law")
        self.assertEqual(doc["edition_date"], date(2026, 8, 4))
        self.assertEqual(doc["source_file"], "law.md")

    def test_defaults_without_registry(self):
        doc = registry.describe("Моя политика.docx", None, None)
        self.assertEqual(doc["title"], "Моя политика")
        self.assertEqual(doc["doc_type"], "unknown")
        self.assertIsNone(doc["number"])
        self.assertIsNone(doc["edition_date"])

    def test_title_from_document_heading(self):
        self.assertEqual(registry.describe("a.md", None, "Закон")["title"], "Закон")
        # строка реестра без названия не затирает заголовок из файла
        self.assertEqual(registry.describe("bare.txt", registry.read_registry(REGISTRY)["bare.txt"], "Закон")["title"],
                         "Закон")


if __name__ == "__main__":
    unittest.main()
