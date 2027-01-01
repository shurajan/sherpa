"""Записи «вопрос — ответ» файлом (фича 23, этап 7): выгрузка в CSV и загрузка из него.
Разбор файла проверяется без базы; перенос между проектами — на тестовой базе, см. tests.support.DbCase.
"""
import unittest
from unittest.mock import patch

from sherpa import config
from sherpa.errors import ProjectError
from sherpa.ingest import context as files
from tests.support import DbCase

REFUSED = 403
QUESTION = "В какой срок направляется отчёт?"
ANSWER = "Отчёт направляется в течение 30 дней после окончания квартала."
TRICKY = 'Срок — 30 дней, см. п. 4.\nДля "малых" компаний: 45; подробности ниже.'


def read(text: str | bytes):
    raw = text if isinstance(text, bytes) else text.encode()
    rows, repeats, problems = files.read_answers(raw, 500, 2500)
    return rows, repeats, [str(p) for p in problems]


class FileTests(unittest.TestCase):
    """Разбор файла. База не нужна."""

    def test_rows_become_entries(self):
        rows, repeats, problems = read(f"question,answer\n{QUESTION},{ANSWER}\nКакая комиссия?,1 %\n")
        self.assertEqual(rows, [{"question": QUESTION, "answer": ANSWER},
                                {"question": "Какая комиссия?", "answer": "1 %"}])
        self.assertEqual((repeats, problems), (0, []))

    def test_columns_may_be_russian_in_any_order_with_extra_ones(self):
        rows, _, _ = read("№;Ответ;Вопрос\n1;Да.;Можно?\n")
        self.assertEqual(rows, [{"question": "Можно?", "answer": "Да."}])

    def test_file_from_excel_in_windows_encoding(self):
        rows, _, _ = read("вопрос;ответ\nМожно?;Да.\n".encode("cp1251"))
        self.assertEqual(rows, [{"question": "Можно?", "answer": "Да."}])

    def test_answer_keeps_its_lines_and_question_becomes_one_line(self):
        rows, _, _ = read('question,answer\n"Какой\nсрок?","Первая строка.\nВторая, с запятой."\n')
        self.assertEqual(rows, [{"question": "Какой срок?", "answer": "Первая строка.\nВторая, с запятой."}])

    def test_written_file_is_read_back_without_loss(self):
        entries = [{"question": QUESTION, "answer": TRICKY}, {"question": "Вопрос; с точкой с запятой?", "answer": "Да."}]
        raw = files.write_answers(entries)
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))          # метка UTF-8: Excel читает русский текст
        self.assertEqual(read(raw), (entries, 0, []))

    def test_bad_rows_are_named_and_do_not_stop_the_rest(self):
        text = ("question,answer\n"          # строка 1
                ",Ответ без вопроса\n"
                "Вопрос без ответа?,\n"
                f"{'в' * 501},Да.\n"
                f"Длинный ответ?,{'о' * 2501}\n"
                "Годный?,Да.\n")
        rows, _, problems = read(text)
        self.assertEqual(rows, [{"question": "Годный?", "answer": "Да."}])
        self.assertEqual(problems, ["строка 2: нет вопроса", "строка 3: нет ответа",
                                    "строка 4: вопрос длиннее 500 знаков", "строка 5: ответ длиннее 2500 знаков"])

    def test_repeated_question_in_the_file_is_taken_once(self):
        rows, repeats, problems = read("question,answer\nМожно?,Да.\nможно?,Нет.\n")
        self.assertEqual((rows, repeats, problems), ([{"question": "Можно?", "answer": "Да."}], 1, []))

    def test_file_without_the_columns_is_refused(self):
        for text, key in (("", "answers.file.empty"), ("\n \n", "answers.file.empty"),
                          ("term,definition\nA,b\n", "answers.file.no_columns"),
                          ("question\nМожно?\n", "answers.file.no_columns")):
            with self.assertRaises(ProjectError) as refused:
                read(text)
            self.assertEqual(refused.exception.text.key, key)

    def test_too_many_rows_are_refused(self):
        text = "question,answer\n" + "".join(f"Вопрос {i}?,Да.\n" for i in range(files.ANSWERS_FILE_MAX + 1))
        with self.assertRaises(ProjectError) as refused:
            read(text)
        self.assertEqual(str(refused.exception.text),
                         "В файле записей: 501, а одним файлом загружается не больше 500. Разделите файл")

    def test_header_only_is_an_empty_list(self):
        self.assertEqual(read("question,answer\n"), ([], 0, []))


class TransferTests(DbCase):
    TOPICS = {"report": ["отчёт", "report"], "fee": ["комисси"]}

    def setUp(self):
        super().setUp()
        self.project = self.new_project(self.one, "Отчётность")
        for question, answer in ((QUESTION, TRICKY), ("Какая комиссия?", "Комиссия — 1 %.")):
            saved = self.one.post(f"/api/projects/{self.project}/answers", json={"question": question, "answer": answer})
            self.assertEqual(saved.status_code, 200, saved.text)

    def export(self, project: int | None = None, client=None):
        return (client or self.one).get(f"/api/projects/{project or self.project}/answers/export")

    def load(self, project: int, raw: bytes | str, client=None):
        raw = raw if isinstance(raw, bytes) else raw.encode()
        return (client or self.one).post(f"/api/projects/{project}/answers/import", files={"file": ("a.csv", raw)})

    def pairs(self, project: int) -> list[tuple[str, str]]:
        """Записи проекта от ранних к поздним."""
        found = self.one.get(f"/api/projects/{project}/answers").json()
        return [(e["question"], e["answer"]) for e in found][::-1]

    def test_export_is_a_file_with_every_entry_earliest_first(self):
        answer = self.export()
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertTrue(answer.headers["content-type"].startswith("text/csv"))
        self.assertIn(f'filename="answers-{self.project}.csv"', answer.headers["content-disposition"])
        rows, _, problems = read(answer.content)
        self.assertEqual(([(r["question"], r["answer"]) for r in rows], problems), (self.pairs(self.project), []))
        self.assertNotIn("user1", answer.content.decode("utf-8-sig"))   # кто писал записи, в файле нет

    def test_exported_file_loads_into_a_new_project_without_loss(self):
        target = self.new_project(self.one, "Отчётность, новая")
        report = self.load(target, self.export().content)
        self.assertEqual((report.status_code, report.json()),
                         (200, {"added": 2, "skipped": 0, "problems": [], "more_problems": 0}))
        self.assertEqual(self.pairs(target), self.pairs(self.project))
        summary = next(p for p in self.one.get("/api/projects").json() if p["id"] == target)
        self.assertEqual((summary["answers"], summary["documents"]), (2, 0))

    def test_loaded_entries_are_found_like_written_ones(self):
        """У загруженной записи свой фрагмент с вектором вопроса и ответа и свой язык."""
        target = self.new_project(self.one, "Новая")
        self.load(target, "question,answer\nWhen is the report due?,Within 30 days after the quarter ends.\n")
        (entry,) = self.one.get(f"/api/projects/{target}/answers").json()
        self.assertEqual((entry["lang"], entry["created_by"]), ("en", "user1"))
        found = self.one.post(f"/api/projects/{target}/answers/similar",
                              json={"question": "Report deadline?", "answer": "30 days."}).json()
        self.assertEqual([e["id"] for e in found], [entry["id"]])

    def test_second_load_adds_nothing(self):
        raw = self.export().content
        report = self.load(self.project, raw).json()
        self.assertEqual((report["added"], report["skipped"]), (0, 2))
        self.embedder.broken = True                              # векторы для повторов не считаются
        self.assertEqual(self.load(self.project, raw).status_code, 200)
        self.assertEqual(len(self.pairs(self.project)), 2)

    def test_entry_with_a_known_question_is_a_repeat_whatever_its_answer(self):
        report = self.load(self.project, f"question,answer\n{QUESTION.upper()},Другой ответ.\nНовый вопрос?,Да.\n").json()
        self.assertEqual((report["added"], report["skipped"]), (1, 1))
        self.assertEqual(self.pairs(self.project)[0], (QUESTION, TRICKY))   # прежняя запись не тронута

    def test_bad_row_is_named_and_the_rest_is_loaded(self):
        report = self.load(self.project, "question,answer\nБез ответа?,\nГодный вопрос?,Да.\n").json()
        self.assertEqual(report, {"added": 1, "skipped": 0, "problems": ["строка 2: нет ответа"], "more_problems": 0})
        self.assertIn(("Годный вопрос?", "Да."), self.pairs(self.project))

    def test_report_is_in_the_language_of_the_interface_and_not_endless(self):
        rows = "".join(f"Вопрос {i}?,\n" for i in range(25))
        report = self.one.post(f"/api/projects/{self.project}/answers/import", headers={"Accept-Language": "en"},
                               files={"file": ("a.csv", f"question,answer\n{rows}".encode())}).json()
        self.assertEqual((report["problems"][0], len(report["problems"]), report["more_problems"]),
                         ("row 2: no answer", 20, 5))

    def test_refused_file_changes_nothing(self):
        for raw in ("", "term,definition\nA,b\n"):
            self.assertEqual(self.load(self.project, raw).status_code, 400)
        self.assertEqual(len(self.pairs(self.project)), 2)

    def test_embedding_failure_loads_nothing(self):
        self.embedder.broken = True
        self.assertEqual(self.load(self.project, "question,answer\nПервый?,Да.\nВторой?,Нет.\n").status_code, 502)
        self.assertEqual(len(self.pairs(self.project)), 2)

    def test_project_of_another_embedding_model_takes_no_entries(self):
        with patch.object(config, "EMBED_MODEL", "other-model"):
            refused = self.load(self.project, "question,answer\nНовый?,Да.\n")
            self.assertEqual(self.export().status_code, 200)     # выгрузить записи можно: так их и переносят
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(len(self.pairs(self.project)), 2)

    def test_file_is_for_owners(self):
        self.describe(self.one, self.project, "Правила отчётности")
        self.add_document(self.project, "policy.md", "Отчёт направляется в срок до 30 дней.")
        self.open_project(self.one, self.project)
        self.assertEqual(self.export(client=self.two).status_code, REFUSED)
        self.assertEqual(self.load(self.project, "question,answer\nЧужой?,Да.\n", self.two).status_code, REFUSED)
        self.assertEqual(len(self.pairs(self.project)), 2)
