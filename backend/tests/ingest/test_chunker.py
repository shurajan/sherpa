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



class EnglishTests(unittest.TestCase):
    """Английский документ: свои слова-заголовки и подписи в пути, общий разбор."""

    def split(self, md: str):
        return chunker.split(md, "en")

    def test_keyword_headings_build_hierarchy(self):
        md = ("Part 1. General provisions\n\nChapter 2 - Reporting\n\nSection 3: Deadlines\n\n"
              "Article 4 Scope\n\nText of the article.\n")
        title, chunks = self.split(md)
        self.assertIsNone(title)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].section,
                         "Part 1. General provisions > Chapter 2 - Reporting > Section 3: Deadlines > Article 4 Scope")
        self.assertEqual(chunks[0].text, "Text of the article.")

    def test_heading_with_title_on_the_next_line(self):
        # Так оформлены акты ЕС: номер статьи и её название — на разных строках
        md = ("TITLE II\n\nCLEARING AND REPORTING\n\nArticle 9\n\nReporting obligation\n\n"
              "1. Counterparties shall report the details of any derivative contract.\n\n"
              "2. The details shall be reported no later than the following working day.\n")
        _, chunks = self.split(md)
        self.assertEqual([c.path for c in chunks], [
            "TITLE II — CLEARING AND REPORTING > Article 9 — Reporting obligation > para. 1",
            "TITLE II — CLEARING AND REPORTING > Article 9 — Reporting obligation > para. 2",
        ])
        self.assertEqual(chunks[0].text, "1. Counterparties shall report the details of any derivative contract.")

    def test_heading_without_title_keeps_the_text_below(self):
        md = "Article 9\n\nCounterparties and CCPs shall ensure that the details are reported.\n"
        _, chunks = self.split(md)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].path, "Article 9")
        self.assertEqual(chunks[0].text, "Counterparties and CCPs shall ensure that the details are reported.")

    def test_sentence_starting_with_a_keyword_is_not_a_heading(self):
        md = ("Article 1 Scope\n\n"
              "Article 5 applies to all counterparties subject to the clearing obligation.\n\n"
              "Section 3 of this Act shall not apply to small undertakings\n\n"
              "Part of the details may be reported by a third party.\n")
        _, chunks = self.split(md)
        self.assertEqual([c.path for c in chunks], ["Article 1 Scope"])
        self.assertIn("Article 5 applies", chunks[0].text)
        self.assertIn("Section 3 of this Act", chunks[0].text)
        self.assertIn("Part of the details", chunks[0].text)

    def test_roman_numbers_and_upper_case(self):
        _, chunks = self.split("CHAPTER IV\n\nARTICLE 12\n\nText.\n")
        self.assertEqual(chunks[0].path, "CHAPTER IV > ARTICLE 12")

    def test_lower_heading_closes_the_previous_one(self):
        md = "Chapter 1 Scope\n\nArticle 1 Subject\n\nFirst.\n\nChapter 2 Duties\n\nArticle 2 Reporting\n\nSecond.\n"
        _, chunks = self.split(md)
        self.assertEqual([c.path for c in chunks],
                         ["Chapter 1 Scope > Article 1 Subject", "Chapter 2 Duties > Article 2 Reporting"])

    def test_clauses_in_brackets(self):
        md = "Section 2 Retention\n\n(1) Records are kept for five years.\n\n(2) Records are then destroyed.\n"
        _, chunks = self.split(md)
        self.assertEqual([c.path for c in chunks],
                         ["Section 2 Retention > para. 1", "Section 2 Retention > para. 2"])
        self.assertEqual(chunks[1].text, "(2) Records are then destroyed.")

    def test_numbered_heading_with_subclauses(self):
        md = "3. Retention periods\n\n3.1. Contracts are kept for five years.\n\n3.2. Logs are kept for one year.\n"
        _, chunks = self.split(md)
        self.assertEqual([c.path for c in chunks],
                         ["3. Retention periods > para. 3.1", "3. Retention periods > para. 3.2"])

    def test_annex_closes_the_main_text(self):
        md = ("Chapter 1 Scope\n\nArticle 1 Subject\n\nMain text.\n\n"
              "ANNEX I\n\n1. First item.\n\n"
              "Annex II to the Regulation\n\nTable of details.\n\n"
              "Appendix A — Forms\n\nForm text.\n\n"
              "Schedule 2: Fees\n\nFee text.\n")
        _, chunks = self.split(md)
        self.assertEqual([c.path for c in chunks],
                         ["Chapter 1 Scope > Article 1 Subject", "ANNEX I > para. 1", "Annex II", "Appendix A", "Schedule 2"])
        self.assertEqual(chunks[2].text, "to the Regulation\n\nTable of details.")
        self.assertEqual(chunks[3].text, "Forms\n\nForm text.")
        self.assertEqual(chunks[4].text, "Fees\n\nFee text.")

    def test_sentence_starting_with_annex_word_is_not_a_heading(self):
        md = ("Article 1 Scope\n\nSchedule a meeting with the supervisor before filing\n\n"
              "Annex I to this Regulation sets out the details to be reported.\n")
        _, chunks = self.split(md)
        self.assertEqual([c.path for c in chunks], ["Article 1 Scope"])

    def test_start_and_parts_are_labelled_in_english(self):
        _, chunks = self.split("Plain text before any heading.\n")
        self.assertEqual(chunks[0].path, "Beginning of the document")
        paragraphs = "\n\n".join(f"Paragraph {i}. " + "word " * 120 for i in range(8))
        _, chunks = self.split("Article 1 Scope\n\n" + paragraphs)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(chunks[0].path, f"Article 1 Scope (part 1 of {len(chunks)})")

    def test_italic_article_with_a_bold_title_below_is_a_heading(self):
        # Так PDF Официального журнала ЕС отдаёт статьи: номер курсивом, название жирным на следующей строке
        text = ("HAS ADOPTED THIS REGULATION:\n\n_Article 2_\n\n**Cleared trades**\n\n"
                "1. A cleared derivative shall be reported as terminated.\n\n"
                "_Article 3_\n\n**Reporting at position level**\n\nPosition level reporting is allowed.\n")
        _, chunks = self.split(text)
        paths = [c.path for c in chunks]
        self.assertIn("Article 2 — Cleared trades > para. 1", paths)
        self.assertIn("Article 3 — Reporting at position level", paths)

    def test_italic_inside_a_line_is_kept(self):
        _, chunks = self.split("Article 1. Scope\n\nThe field _file_name_ and the word _term_ stay as written.\n")
        self.assertIn("_file_name_ and the word _term_", chunks[-1].text)

    def test_russian_words_are_not_headings_in_an_english_document(self):
        _, chunks = self.split("Статья 1. Основные понятия\n\nТекст.\n")
        self.assertEqual([c.path for c in chunks], ["Beginning of the document"])

    def test_english_words_are_not_headings_in_a_russian_document(self):
        _, chunks = chunker.split("Article 1 Scope\n\nText.\n")
        self.assertEqual([c.path for c in chunks], ["Начало документа"])

    def test_unknown_language_uses_default_rules(self):
        _, chunks = chunker.split("Статья 1. Основные понятия\n\nТекст.\n", "de")
        self.assertEqual([c.path for c in chunks], ["Статья 1. Основные понятия"])


if __name__ == "__main__":
    unittest.main()