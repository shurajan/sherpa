"""Документы на английском: язык документа, нарезка при загрузке, поиск по словам и язык поиска у модели."""
from sherpa import config
from sherpa.api.deps import connect
from sherpa.rag import search
from sherpa.storage import context

from tests.support import DbCase, reply

ENGLISH = ("# Regulation on OTC derivatives\n\n"
           "Article 9\n\nReporting obligation\n\n"
           "1. Counterparties shall report the details of any derivative contract to a trade repository.\n\n"
           "2. The reporting requirements apply from the day the contract is concluded.\n").encode()
RUSSIAN = ("# Положение об отчётности\n\n"
           "Статья 9. Порядок отчётности\n\n"
           "1. Контрагенты передают сведения о деривативах в торговый репозитарий.\n\n"
           "2. Требования к отчётности действуют со дня заключения договора.\n").encode()


class EnglishDocumentsTests(DbCase):
    TOPICS = {"отчётность": ["report", "отчётност", "сведен"]}

    def setUp(self):
        super().setUp()
        self.project = self.new_project(self.one, "Деривативы")

    def upload(self, *files: tuple[str, bytes]) -> list[dict]:
        answer = self.one.post(f"/api/projects/{self.project}/documents",
                               files=[("files", file) for file in files])
        return self.events(answer)

    def documents(self) -> dict[str, dict]:
        rows = self.one.get(f"/api/projects/{self.project}/documents").json()
        return {row["source_file"]: row for row in rows}

    def paths(self, source_file: str) -> list[str]:
        return [row["path"] for row in self.run_sql(
            "SELECT c.path FROM chunks c JOIN documents d ON d.id = c.doc_id WHERE d.source_file = %s ORDER BY c.seq",
            (source_file,))]

    def search(self, query: str) -> list[dict]:
        conn = connect()
        try:
            return search.hybrid_search(conn, self.embedder, self.project, query)
        finally:
            conn.close()

    def test_language_is_detected_on_upload(self):
        events = self.upload(("emir.md", ENGLISH), ("rules.md", RUSSIAN))
        done = {e["name"]: e["lang"] for e in events if e["type"] == "file_done"}
        self.assertEqual(done, {"emir.md": "en", "rules.md": "ru"})
        documents = self.documents()
        self.assertEqual((documents["emir.md"]["lang"], documents["rules.md"]["lang"]), ("en", "ru"))

    def test_each_document_is_cut_by_the_rules_of_its_language(self):
        self.upload(("emir.md", ENGLISH), ("rules.md", RUSSIAN))
        self.assertEqual(self.paths("emir.md"), ["Article 9 — Reporting obligation > para. 1",
                                                 "Article 9 — Reporting obligation > para. 2"])
        self.assertEqual(self.paths("rules.md"), ["Статья 9. Порядок отчётности > п. 1",
                                                  "Статья 9. Порядок отчётности > п. 2"])

    def test_registry_language_wins_over_detected(self):
        self.upload(("emir.md", ENGLISH), ("registry.csv", b"file,lang\nemir.md,ru\n"))
        self.assertEqual(self.documents()["emir.md"]["lang"], "ru")
        # По русским правилам «Article 9» — не заголовок: путь начинается с начала документа
        self.assertEqual(self.paths("emir.md")[-1], "Начало документа > п. 2")

    def test_registry_changes_language_of_a_loaded_document(self):
        self.upload(("emir.md", ENGLISH))
        before = self.paths("emir.md")
        events = self.upload(("registry.csv", b"file,lang\nemir.md,ru\n"))
        self.assertEqual([e["updated"] for e in events if e["type"] == "done"], [1])
        self.assertEqual(self.documents()["emir.md"]["lang"], "ru")
        self.assertEqual(self.paths("emir.md"), before)          # нарезка прежняя: оригинал не хранится
        # Строка реестра без языка язык не трогает
        self.upload(("registry.csv", b"file,title\nemir.md,EMIR\n"))
        self.assertEqual(self.documents()["emir.md"]["lang"], "ru")

    def test_unknown_language_in_registry_stops_the_upload(self):
        answer = self.one.post(f"/api/projects/{self.project}/documents",
                               files=[("files", ("emir.md", ENGLISH)), ("files", ("registry.csv", b"file,lang\nemir.md,de\n"))])
        self.assertEqual(answer.status_code, 400)
        self.assertIn("emir.md", answer.text)
        self.assertEqual(self.documents(), {})

    def test_example_corpus_loads_as_english(self):
        folder = config.ROOT / "examples" / "corpus-en"
        events = self.upload(*((path.name, path.read_bytes()) for path in sorted(folder.iterdir())))
        self.assertEqual([e for e in events if e["type"] == "file_error"], [])
        documents = self.documents()
        self.assertEqual({name: row["lang"] for name, row in documents.items()},
                         {"sample-reporting-rules.md": "en", "sample-records-policy.txt": "en"})
        self.assertEqual(documents["sample-records-policy.txt"]["title"], "Records Retention Policy (sample)")
        self.assertIn("TITLE II — REPORTING > CHAPTER 1 — Reporting obligation > Article 3 — Duty to report > para. 2",
                      self.paths("sample-reporting-rules.md"))
        self.assertIn("Part 2. Retention > Section 3. Retention periods > para. 2",
                      self.paths("sample-records-policy.txt"))
        found = self.search("How long are reports kept?")
        self.assertIn("five years", found[0]["text"])

    def test_word_search_finds_another_form_of_an_english_word(self):
        self.upload(("emir.md", ENGLISH))
        by_words = {row["text"][:2]: row["fts_rank"] for row in self.search("requirement contracts")}
        self.assertIsNotNone(by_words["1."])                     # «contracts» нашло «contract»
        self.assertIsNotNone(by_words["2."])                     # «requirement» нашло «requirements»

    def test_english_stop_words_do_not_match(self):
        self.upload(("emir.md", ENGLISH))
        self.assertEqual([row["fts_rank"] for row in self.search("the of to a")], [None, None])

    def test_both_languages_are_found_in_a_mixed_project(self):
        self.upload(("emir.md", ENGLISH), ("rules.md", RUSSIAN))
        english = [row for row in self.search("reporting requirements") if row["fts_rank"]]
        russian = [row for row in self.search("требование отчётности") if row["fts_rank"]]
        self.assertEqual({row["title"] for row in english}, {"Regulation on OTC derivatives"})
        self.assertEqual({row["title"] for row in russian}, {"Положение об отчётности"})
        # Запрос на двух языках находит по словам фрагменты обоих документов: одни других не вытесняют
        both = {row["title"] for row in self.search("reporting отчётность") if row["fts_rank"]}
        self.assertEqual(both, {"Regulation on OTC derivatives", "Положение об отчётности"})

    def test_glossary_matches_an_english_term_in_another_form(self):
        self.run_sql("INSERT INTO glossary (project_id, term, synonyms, definition) VALUES (%s, %s, %s, %s)",
                     (self.project, "trade repository", ["TR"], "торговый репозитарий"))
        conn = connect()
        try:
            found = context.match(conn, self.project, "Which trade repositories accept reports?", 5)
            missed = context.match(conn, self.project, "Which trades are reported?", 5)
        finally:
            conn.close()
        self.assertEqual([t["term"] for t in found], ["trade repository"])
        self.assertEqual(missed, [])

    def test_model_is_told_the_languages_of_project_documents(self):
        def asked_with() -> str:
            self.llm.requests.clear()
            self.llm.replies.append(reply("No answer was found in the uploaded documents."))
            events = self.events(self.one.post("/api/chat", json={"project_id": self.project, "question": "deadline?"}))
            self.assertEqual(events[-1]["type"], "done", events[-1])
            return self.llm.requests[0][0]["content"]

        self.upload(("emir.md", ENGLISH))
        self.assertIn("Документы проекта — на английском", asked_with())
        self.upload(("rules.md", RUSSIAN))
        self.assertIn("Документы проекта — на русском и на английском", asked_with())
