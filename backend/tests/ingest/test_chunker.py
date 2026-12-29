"""Юнит-тесты нарезки: структура, пути, нарезка длинных пунктов. База и модели не нужны."""
import unittest

from sherpa.ingest import chunker


class SplitTests(unittest.TestCase):
    def test_empty_input(self):
        title, chunks = chunker.split("")
        self.assertIsNone(title)
        self.assertEqual(chunks, [])

    def test_doc_title_and_clauses(self):
        md = (
            "# Учебный закон\n\n"
            "## Раздел 1. Общие положения\n\n"
            "1.1. Первый пункт.\n\n"
            "1.2. Второй пункт.\n"
        )
        title, chunks = chunker.split(md)
        self.assertEqual(title, "Учебный закон")
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0].section, "Раздел 1. Общие положения")
        self.assertEqual(chunks[0].path, "Раздел 1. Общие положения > п. 1.1")
        self.assertEqual(chunks[0].text, "1.1. Первый пункт.")
        self.assertEqual(chunks[1].path, "Раздел 1. Общие положения > п. 1.2")

    def test_keyword_headings_build_hierarchy(self):
        md = "Раздел 1. Общие положения\n\nСтатья 1. Основные понятия\n\nТекст статьи.\n"
        title, chunks = chunker.split(md)
        self.assertIsNone(title)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].section, "Раздел 1. Общие положения > Статья 1. Основные понятия")
        self.assertEqual(chunks[0].path, chunks[0].section)
        self.assertEqual(chunks[0].text, "Текст статьи.")

    def test_long_keyword_heading_recognized(self):
        title = ("Статья 53. " + "Прекращение права на осуществление деятельности " * 5).strip()
        self.assertGreater(len(title), 200)
        md = f"{title}\n\n1. Текст пункта.\n"
        _, chunks = chunker.split(md)
        self.assertEqual(chunks[0].section, title)
        self.assertEqual(chunks[0].path, f"{title} > п. 1")

    def test_keyword_without_number_is_not_heading(self):
        md = "Статья закона устанавливает требования.\n\n1. Текст пункта.\n"
        _, chunks = chunker.split(md)
        self.assertEqual(chunks[0].section, "Начало документа")
        self.assertIn("Статья закона устанавливает требования.", chunks[0].text)

    def test_heading_stack_pops_on_same_level(self):
        md = "## Раздел 1\n\n### Глава 1\n\nТекст главы.\n\n## Раздел 2\n\nТекст раздела.\n"
        _, chunks = chunker.split(md)
        self.assertEqual(chunks[0].section, "Раздел 1 > Глава 1")
        self.assertEqual(chunks[1].section, "Раздел 2")

    def test_numbered_heading_detected_by_next_clause(self):
        md = "3. Порядок хранения\n\n3.1. Хранить три года.\n\n3.2. Удалять после срока.\n"
        _, chunks = chunker.split(md)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0].section, "3. Порядок хранения")
        self.assertEqual(chunks[0].path, "3. Порядок хранения > п. 3.1")
        self.assertEqual(chunks[1].path, "3. Порядок хранения > п. 3.2")

    def test_plain_numbered_list_is_not_heading(self):
        md = "1. Первый шаг.\n\n2. Второй шаг.\n"
        _, chunks = chunker.split(md)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0].section, "Начало документа")
        self.assertEqual(chunks[0].path, "Начало документа > п. 1")
        self.assertEqual(chunks[1].path, "Начало документа > п. 2")

    def test_clause_keeps_following_paragraphs(self):
        md = "2.1. Первый абзац пункта.\n\nПродолжение пункта.\n\n2.2. Другой пункт.\n"
        _, chunks = chunker.split(md)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0].text, "2.1. Первый абзац пункта.\n\nПродолжение пункта.")
        self.assertEqual(chunks[1].text, "2.2. Другой пункт.")

    def test_bold_markup_stripped(self):
        md = "**2.1. Срок уведомления — 24 часа.**\n"
        _, chunks = chunker.split(md)
        self.assertEqual(chunks[0].text, "2.1. Срок уведомления — 24 часа.")
        self.assertEqual(chunks[0].path, "Начало документа > п. 2.1")

    def test_horizontal_rules_removed(self):
        md = "Первый абзац.\n\n---\n\nВторой абзац.\n"
        _, chunks = chunker.split(md)
        self.assertEqual(len(chunks), 1)
        self.assertNotIn("---", chunks[0].text)
        self.assertIn("Первый абзац.", chunks[0].text)
        self.assertIn("Второй абзац.", chunks[0].text)

    def test_preamble_goes_to_default_section(self):
        md = "Вводный текст.\n\n## Раздел 1\n\nТекст раздела.\n"
        _, chunks = chunker.split(md)
        self.assertEqual(chunks[0].section, "Начало документа")
        self.assertEqual(chunks[0].text, "Вводный текст.")
        self.assertEqual(chunks[1].section, "Раздел 1")

    def test_h1_after_text_is_heading_not_title(self):
        md = "Вводный текст.\n\n# Заголовок\n\nТекст.\n"
        title, chunks = chunker.split(md)
        self.assertIsNone(title)
        self.assertEqual(chunks[0].section, "Начало документа")
        self.assertEqual(chunks[1].section, "Заголовок")


class AppendixTests(unittest.TestCase):
    def test_appendix_closes_main_sections(self):
        _, chunks = chunker.split(
            "Глава 6. Заключительные положения\n\n1. Положение вступает в силу.\n\n"
            "**Приложение 1**\n**к** Положению **Банка России**\n\n1. Требования к лицам.\n2. Порядок оценки.\n"
        )
        self.assertEqual([c.path for c in chunks], [
            "Глава 6. Заключительные положения > п. 1",
            "Приложение 1",
            "Приложение 1 > п. 1",
            "Приложение 1 > п. 2",
        ])
        self.assertEqual(chunks[1].text, "к Положению Банка России")
        self.assertEqual(chunks[2].section, "Приложение 1")

    def test_next_appendix_replaces_previous(self):
        _, chunks = chunker.split("Приложение 1\n\n1. Первый.\n\nПриложение 2\n\n1. Второй.\n")
        self.assertEqual([c.path for c in chunks], ["Приложение 1 > п. 1", "Приложение 2 > п. 1"])

    def test_headings_inside_appendix_are_nested(self):
        _, chunks = chunker.split("Приложение\n\nГлава 1. Общие требования\n\n1. Текст.\n")
        self.assertEqual(chunks[0].path, "Приложение > Глава 1. Общие требования > п. 1")

    def test_heading_forms(self):
        for line, title in [
            ("Приложение", "Приложение"),
            ("Приложение № 2", "Приложение № 2"),
            ("Приложение N 3", "Приложение N 3"),
            ("ПРИЛОЖЕНИЕ 4", "ПРИЛОЖЕНИЕ 4"),
            ("Приложение А", "Приложение А"),
        ]:
            with self.subTest(line=line):
                _, chunks = chunker.split(f"{line}\n\n1. Текст.\n")
                self.assertEqual(chunks[0].path, f"{title} > п. 1")

    def test_rest_of_heading_line_stays_in_text(self):
        _, chunks = chunker.split("Приложение 1 к Положению о хранении ключей\n\n1. Текст.\n")
        self.assertEqual(chunks[0].path, "Приложение 1")
        self.assertEqual(chunks[0].text, "к Положению о хранении ключей")
        self.assertEqual(chunks[1].path, "Приложение 1 > п. 1")

    def test_sentence_about_appendix_is_not_heading(self):
        for line in [
            "Приложение 1 к настоящему Положению применяется с 1 января.",
            "Приложения 1 и 2 являются неотъемлемой частью Положения",
            "Приложение к договору подписывается сторонами:",
        ]:
            with self.subTest(line=line):
                _, chunks = chunker.split(f"Глава 1. Общие положения\n\n1. Пункт.\n{line}\n")
                self.assertEqual([c.path for c in chunks], ["Глава 1. Общие положения > п. 1"])


class LongTextTests(unittest.TestCase):
    def test_long_clause_split_into_parts(self):
        paragraphs = [f"Абзац {i}. " + "текст " * 100 for i in range(6)]
        md = "5.1. " + "\n\n".join(paragraphs)
        _, chunks = chunker.split(md)
        self.assertGreater(len(chunks), 1)
        total = len(chunks)
        for i, c in enumerate(chunks, 1):
            self.assertLessEqual(len(c.text), chunker.MAX_CHARS)
            self.assertEqual(c.section, "Начало документа")
            self.assertEqual(c.path, f"Начало документа > п. 5.1 (часть {i} из {total})")
        joined = "\n\n".join(c.text for c in chunks)
        for i in range(6):
            self.assertIn(f"Абзац {i}.", joined)

    def test_single_long_paragraph_is_split_without_loss(self):
        paragraph = " ".join(f"слово{i}" for i in range(1200))
        md = "6.1. " + paragraph
        _, chunks = chunker.split(md)
        self.assertGreater(len(chunks), 1)
        for c in chunks:
            self.assertLessEqual(len(c.text), chunker.MAX_CHARS)
        self.assertEqual(" ".join(c.text for c in chunks), md)

    def test_unbroken_text_longer_than_limit(self):
        text = "я" * (chunker.MAX_CHARS * 2 + 100)
        parts = chunker._split_long(text)
        self.assertGreater(len(parts), 1)
        for p in parts:
            self.assertLessEqual(len(p), chunker.MAX_CHARS)
        self.assertEqual("".join(parts), text)

    def test_short_text_returned_as_is(self):
        self.assertEqual(chunker._split_long("Короткий пункт."), ["Короткий пункт."])


if __name__ == "__main__":
    unittest.main()