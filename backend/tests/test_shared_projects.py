"""Общие проекты: люди проекта и приглашения, поиск людей, вопросы без ответа, популярность.
Нужна база: см. tests.support.DbCase."""
from sherpa.auth.store import Store
from tests.support import DbCase, browser, sign_in

NOT_FOUND, REFUSED = 404, 403


class OpeningTests(DbCase):
    def test_new_project_is_private_and_owned_by_its_creator(self):
        project = self.new_project(self.one, "Правила")
        access = self.one.get(f"/api/projects/{project}/access").json()
        self.assertEqual(access["audience"], "private")
        self.assertEqual([(m["name"], m["role"], m["me"]) for m in access["members"]], [("user1", "owner", True)])

    def test_project_opens_only_with_description_and_documents(self):
        project = self.new_project(self.one, "Правила")
        refused = self.one.put(f"/api/projects/{project}/audience", json={"audience": "all"})
        self.assertEqual(refused.status_code, 400)
        self.assertIn("сохраните описание", refused.json()["detail"])
        self.describe(self.one, project, "Правила отчётности")
        refused = self.one.put(f"/api/projects/{project}/audience", json={"audience": "all"})
        self.assertIn("хотя бы один документ", refused.json()["detail"])
        self.add_document(project, "a.md", "Текст.")
        self.open_project(self.one, project, "all")
        self.assertEqual([p["id"] for p in self.catalog(self.two)], [project])

    def test_shared_project_keeps_its_description(self):
        project = self.shared_project(self.one, "Правила", "Правила отчётности")
        refused = self.one.put(f"/api/projects/{project}/about", json={"description": "  ", "examples": []})
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(self.one.get(f"/api/projects/{project}/about").json()["description"], "Правила отчётности")

    def test_description_is_saved_without_a_vector_when_embeddings_are_down(self):
        project = self.new_project(self.one, "Правила")
        self.embedder.broken = True
        saved = self.describe(self.one, project, "Правила отчётности", ["Когда сдавать отчёт?", "  "])
        self.assertEqual((saved["description"], saved["examples"], saved["by_meaning"]),
                         ("Правила отчётности", ["Когда сдавать отчёт?"], False))
        self.embedder.broken = False
        self.assertTrue(self.describe(self.one, project, "Правила отчётности")["by_meaning"])

    def test_about_page_is_for_everyone_who_sees_the_project(self):
        project = self.shared_project(self.one, "Правила", "Правила отчётности")
        about = self.two.get(f"/api/projects/{project}/about").json()
        self.assertEqual((about["description"], about["owners"], about["audience"]),
                         ("Правила отчётности", ["user1"], "all"))
        self.assertNotIn("members", about)


class PeopleTests(DbCase):
    def setUp(self):
        super().setUp()
        self.project = self.shared_project(self.one, "Правила", "Правила отчётности", audience="listed")

    def members(self, client=None) -> list[tuple]:
        people = (client or self.one).get(f"/api/projects/{self.project}/access").json()["members"]
        return [(m["name"] or m["email"], m["role"], m["pending"]) for m in people]

    def test_named_person_sees_the_project_and_others_do_not(self):
        self.assertEqual(self.catalog(self.two), [])
        self.add_person(self.one, self.project, "user", user_id=self.id2)
        self.assertEqual([p["id"] for p in self.catalog(self.two)], [self.project])
        self.assertEqual(self.two.get(f"/api/projects/{self.project}/documents").status_code, 200)
        self.assertEqual(self.catalog(self.three), [])
        self.assertEqual(self.three.get(f"/api/projects/{self.project}/documents").status_code, NOT_FOUND)

    def test_named_person_loses_access_when_the_project_is_closed(self):
        self.add_person(self.one, self.project, "user", user_id=self.id2)
        self.open_project(self.one, self.project, "private")
        self.assertEqual(self.two.get(f"/api/projects/{self.project}/about").status_code, NOT_FOUND)
        self.assertIn(("user2", "user", False), self.members())   # запись остаётся: доступ вернётся с открытием

    def test_person_is_added_by_email_at_once_if_already_signed_in(self):
        self.add_person(self.one, self.project, "user", email="USER2@sherpa.test")
        self.assertIn(("user2", "user", False), self.members())
        self.assertEqual(len(self.catalog(self.two)), 1)

    def test_invitation_waits_for_the_first_sign_in(self):
        with self.subTest("до первого входа"):
            self.run_sql("DELETE FROM users WHERE id = %s", (self.id3,))   # user3 в Sherpa ещё не входил
            self.add_person(self.one, self.project, "user", email="user3@sherpa.test")
            self.assertIn(("user3@sherpa.test", "user", True), self.members())
        with self.subTest("после входа"):
            late = browser()
            sign_in(self.idp, late, "user3")
            self.assertEqual([p["id"] for p in self.catalog(late)], [self.project])
            self.assertIn(("Анна Третья", "user", False), self.members())

    def test_unverified_email_does_not_take_an_invitation(self):
        self.run_sql("DELETE FROM users WHERE id = %s", (self.id3,))
        self.add_person(self.one, self.project, "owner", email="user3@sherpa.test")
        store = Store(session_hours=1)
        who = {"issuer": "http://other", "subject": "x", "name": "Самозванец", "email": "user3@sherpa.test"}
        store.sign_in({**who, "email_verified": False})
        self.assertIn(("user3@sherpa.test", "owner", True), self.members())

    def test_same_person_is_not_added_twice(self):
        self.add_person(self.one, self.project, "user", user_id=self.id2)
        for body in ({"role": "owner", "user_id": self.id2}, {"role": "user", "email": "user2@sherpa.test"}):
            answer = self.one.post(f"/api/projects/{self.project}/people", json=body)
            self.assertEqual((answer.status_code, answer.json()["detail"]), (400, "Этот человек уже есть в проекте"))
        self.add_person(self.one, self.project, "user", email="new@sherpa.test")
        again = self.one.post(f"/api/projects/{self.project}/people", json={"role": "user", "email": "New@sherpa.test"})
        self.assertEqual(again.status_code, 400)

    def test_bad_email_and_unknown_person_are_refused(self):
        bad = self.one.post(f"/api/projects/{self.project}/people", json={"role": "user", "email": "не адрес"})
        self.assertEqual(bad.status_code, 400)
        unknown = self.one.post(f"/api/projects/{self.project}/people", json={"role": "user", "user_id": 999})
        self.assertEqual(unknown.status_code, NOT_FOUND)

    def test_second_owner_of_a_private_project_sees_and_fills_it(self):
        self.open_project(self.one, self.project, "private")
        self.add_person(self.one, self.project, "owner", user_id=self.id3)
        self.assertEqual([(p["id"], p["role"]) for p in self.three.get("/api/projects").json()],
                         [(self.project, "owner")])
        self.assertEqual(self.three.put(f"/api/projects/{self.project}/note",
                                        files={"file": ("n.txt", b"note")}).status_code, 200)

    def test_role_change_takes_effect_with_the_next_request(self):
        people = self.add_person(self.one, self.project, "owner", user_id=self.id3)
        person = next(m["id"] for m in people if m["user_id"] == self.id3)
        self.assertEqual(self.three.get(f"/api/projects/{self.project}/access").status_code, 200)
        changed = self.one.patch(f"/api/projects/{self.project}/people/{person}", json={"role": "user"})
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.three.get(f"/api/projects/{self.project}/access").status_code, REFUSED)
        self.assertEqual(self.three.delete(f"/api/projects/{self.project}").status_code, REFUSED)
        self.assertEqual(self.three.get(f"/api/projects/{self.project}/documents").status_code, 200)
        self.one.delete(f"/api/projects/{self.project}/people/{person}")
        self.assertEqual(self.three.get(f"/api/projects/{self.project}/documents").status_code, NOT_FOUND)

    def test_last_owner_cannot_leave_or_be_demoted(self):
        me = self.one.get(f"/api/projects/{self.project}/access").json()["members"][0]["id"]
        for answer in (self.one.delete(f"/api/projects/{self.project}/people/{me}"),
                       self.one.patch(f"/api/projects/{self.project}/people/{me}", json={"role": "user"})):
            self.assertEqual(answer.status_code, 400)
            self.assertIn("хотя бы один владелец", answer.json()["detail"])
        # Приглашённый, но не входивший владелец проектом распорядиться не может — он не в счёт
        self.add_person(self.one, self.project, "owner", email="later@sherpa.test")
        self.assertEqual(self.one.delete(f"/api/projects/{self.project}/people/{me}").status_code, 400)
        self.assertEqual(self.members()[0], ("user1", "owner", False))

    def test_owner_leaves_when_another_owner_stays(self):
        people = self.add_person(self.one, self.project, "owner", user_id=self.id3)
        me = next(m["id"] for m in people if m["me"])
        self.assertEqual(self.one.delete(f"/api/projects/{self.project}/people/{me}").status_code, 200)
        self.assertEqual(self.one.get(f"/api/projects/{self.project}/about").status_code, NOT_FOUND)
        self.assertEqual(self.members(self.three), [("Анна Третья", "owner", False)])
        # Любой владелец может убрать другого — в том числе создателя проекта; проект остаётся
        self.assertEqual(self.run_sql("SELECT created_by FROM projects WHERE id = %s", (self.project,)),
                         [{"created_by": self.id1}])

    def test_people_of_another_project_are_out_of_reach(self):
        other = self.new_project(self.two, "Чужой")
        theirs = self.two.get(f"/api/projects/{other}/access").json()["members"][0]["id"]
        self.add_person(self.two, other, "owner", user_id=self.id3)
        answer = self.one.delete(f"/api/projects/{self.project}/people/{theirs}")
        self.assertEqual(answer.status_code, NOT_FOUND)
        self.assertEqual(len(self.two.get(f"/api/projects/{other}/access").json()["members"]), 2)


class PeopleSearchTests(DbCase):
    def find(self, text: str, client=None) -> list[str]:
        answer = (client or self.one).get("/api/people", params={"q": text})
        self.assertEqual(answer.status_code, 200, answer.text)
        return [p["name"] for p in answer.json()]

    def test_by_start_of_name_word_or_email(self):
        self.assertEqual(self.find("анн"), ["Анна Третья"])
        self.assertEqual(self.find("ТРЕТ"), ["Анна Третья"])     # начало второго слова имени
        self.assertEqual(self.find("user3@"), ["Анна Третья"])   # начало адреса
        self.assertEqual(self.find("us"), ["user1", "user2", "Анна Третья"])
        self.assertEqual(self.find("нна"), [])                   # середина слова не ищется

    def test_short_or_wildcard_query_returns_nobody(self):
        for text in ("", "u", " a ", "%%", "__"):
            self.assertEqual(self.find(text), [], text)

    def test_answer_is_short_and_carries_only_name_and_email(self):
        for n in range(12):
            self.run_sql("INSERT INTO users (issuer, subject, name, email) VALUES ('i', %s, %s, %s)",
                         (f"s{n}", f"Борис {n:02}", f"boris{n}@sherpa.test"))
        answer = self.one.get("/api/people", params={"q": "борис"}).json()
        self.assertEqual(len(answer), 8)
        self.assertEqual(set(answer[0]), {"id", "name", "email"})

    def test_needs_sign_in(self):
        self.assertEqual(browser().get("/api/people", params={"q": "user"}).status_code, 401)


class UnansweredTests(DbCase):
    def setUp(self):
        super().setUp()
        self.project = self.shared_project(self.one, "Правила", "Правила отчётности")
        self.add_person(self.one, self.project, "owner", user_id=self.id3)

    def unanswered(self, client=None) -> list[dict]:
        answer = (client or self.one).get("/api/unanswered")
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def waiting(self, client=None) -> int:
        """Сколько вопросов ждут владельца: число на проекте в списке проектов."""
        projects = (client or self.one).get("/api/projects").json()
        return next(p["unanswered"] for p in projects if p["id"] == self.project)

    def close(self, client, log_id: int, resolution: str = "handled", project: int | None = None):
        return client.post(f"/api/projects/{project or self.project}/unanswered/{log_id}/resolve",
                           json={"resolution": resolution})

    def test_shows_questions_without_sources_or_rated_incorrect(self):
        source = [{"id": 1, "title": "Документ"}]
        no_answer = self.log_question(self.project, self.id2, "без источника")
        wrong = self.log_question(self.project, self.id2, "неверно", sources=source, rating="incorrect",
                                  comment="не та редакция")
        self.log_question(self.project, self.id2, "с источником", sources=source)
        self.log_question(self.project, self.id2, "верно", sources=source, rating="correct")
        self.log_question(self.project, self.id1, "вопрос владельца")       # владельцы проверяют проект
        self.log_question(self.project, self.id3, "вопрос второго владельца", rating="incorrect")
        found = {q["id"]: q for q in self.unanswered()}
        self.assertEqual(set(found), {no_answer, wrong})
        self.assertEqual((found[no_answer]["question"], found[no_answer]["reason"]), ("без источника", "no_sources"))
        self.assertEqual((found[wrong]["reason"], found[wrong]["comment"]), ("incorrect", "не та редакция"))

    def test_comment_without_a_rating_reaches_the_owners(self):
        source = [{"id": 1, "title": "Документ"}]
        noted = self.log_question(self.project, self.id2, "с замечанием", sources=source)
        self.log_question(self.project, self.id2, "верно, с пояснением", sources=source, rating="correct",
                          comment="всё так")
        self.log_question(self.project, self.id1, "замечание владельца", sources=source, comment="проверка")
        self.assertEqual(self.unanswered(), [])
        saved = self.two.post("/api/rate", json={"log_id": noted, "comment": "не хватает приложения 2"})
        self.assertEqual(saved.status_code, 200)
        (question,) = self.unanswered()
        self.assertEqual((question["id"], question["reason"], question["comment"]),
                         (noted, "comment", "не хватает приложения 2"))
        self.assertEqual(self.waiting(), 1)
        # Человек поставил «верно»: замечание перестало быть поводом для владельцев
        self.assertEqual(self.two.post("/api/rate", json={"log_id": noted, "rating": "correct"}).status_code, 200)
        self.assertEqual(self.unanswered(), [])

    def test_question_names_its_project_and_asker(self):
        """Спросивший владельцам назван (фича 23): вопрос бывает проще выяснить разговором."""
        self.log_question(self.project, self.id2, "без источника")
        (question,) = self.unanswered()
        self.assertEqual(set(question), {"id", "project_id", "project_name", "created_at", "question", "answer",
                                         "sources", "comment", "reason", "asker"})
        self.assertEqual((question["project_id"], question["project_name"]), (self.project, "Правила"))
        self.assertEqual(question["asker"]["name"], "user2")

    def test_owners_see_the_answer_the_person_got(self):
        source = [{"id": 7, "title": "Регламент", "doc_type": "law", "number": "648", "edition_date": None,
                   "path": "Статья 9 > п. 1", "text": "полный текст пункта"}]
        self.log_question(self.project, self.id2, "неверно", sources=source, rating="incorrect", days_ago=1)
        self.log_question(self.project, self.id2, "без источника")
        wrong, without = self.unanswered()
        self.assertEqual(wrong["answer"], "ответ")
        self.assertEqual(wrong["sources"], [{"id": 7, "title": "Регламент", "doc_type": "law", "number": "648",
                                             "edition_date": None, "path": "Статья 9 > п. 1"}])
        self.assertEqual((without["answer"], without["sources"]), ("ответ", []))

    def test_one_list_for_all_owned_projects_earliest_first(self):
        second = self.shared_project(self.one, "Отпуска", "Отпуска и больничные")
        theirs = self.shared_project(self.two, "Чужой", "Другое")
        late = self.log_question(self.project, self.id2, "поздний")
        early = self.log_question(second, self.id2, "ранний", days_ago=3)
        middle = self.log_question(self.project, self.id2, "средний", days_ago=1)
        self.log_question(theirs, self.id3, "в чужом проекте")
        found = self.unanswered()
        self.assertEqual([q["id"] for q in found], [early, middle, late])
        self.assertEqual([q["project_name"] for q in found], ["Отпуска", "Правила", "Правила"])
        # Каждый видит вопросы только своих проектов; пользователь проекта и посторонний — ничего
        self.assertEqual([q["question"] for q in self.unanswered(self.two)], ["в чужом проекте"])
        self.assertEqual([q["id"] for q in self.unanswered(self.three)], [middle, late])

    def test_waiting_number_is_for_owners_only(self):
        self.log_question(self.project, self.id2, "без источника")
        self.assertEqual((self.waiting(), self.waiting(self.three), self.waiting(self.two)), (1, 1, 0))
        self.assertNotIn("unanswered", self.one.get(f"/api/projects/{self.project}/access").json())

    def test_closed_question_leaves_the_list_for_every_owner(self):
        handled = self.log_question(self.project, self.id2, "без источника")
        rude = self.log_question(self.project, self.id2, "ерунда")
        self.assertEqual(self.waiting(), 2)
        self.assertEqual(self.close(self.three, handled).status_code, 200)
        self.assertEqual(self.close(self.one, rude, "dismissed").status_code, 200)   # оставлен без ответа
        self.assertEqual((self.unanswered(), self.unanswered(self.three), self.waiting()), ([], [], 0))
        self.assertEqual(self.close(self.one, handled).status_code, NOT_FOUND)       # закрыт: закрывать нечего
        closed = self.run_sql("SELECT id, resolution, resolved_by FROM query_log ORDER BY id")
        self.assertEqual([(r["id"], r["resolution"], r["resolved_by"]) for r in closed],
                         [(handled, "handled", self.id3), (rude, "dismissed", self.id1)])

    def test_closing_needs_a_known_way(self):
        log_id = self.log_question(self.project, self.id2, "без источника")
        for body in ({}, {"resolution": "deleted"}, {"resolution": "answered"}):
            answer = self.one.post(f"/api/projects/{self.project}/unanswered/{log_id}/resolve", json=body)
            self.assertEqual(answer.status_code, 422)
        self.assertEqual(self.waiting(), 1)

    def test_question_of_another_project_cannot_be_closed_here(self):
        other = self.shared_project(self.two, "Чужой", "Другое")
        log_id = self.log_question(other, self.id3, "без источника")
        self.assertEqual(self.close(self.one, log_id).status_code, NOT_FOUND)
        self.assertEqual(self.close(self.one, log_id, project=other).status_code, REFUSED)   # не владелец
        self.assertEqual(len(self.unanswered(self.two)), 1)

    def test_project_user_cannot_close_a_question(self):
        log_id = self.log_question(self.project, self.id2, "без источника")
        self.assertEqual(self.close(self.two, log_id).status_code, REFUSED)
        self.assertEqual(self.unanswered(self.two), [])
        self.assertEqual(self.waiting(), 1)


class PopularityTests(DbCase):
    def ask(self, project: int, user_id: int, times: int, days_ago: float = 0):
        for _ in range(times):
            self.log_question(project, user_id, sources=[{"id": 1}], days_ago=days_ago)

    def strangers(self, count: int) -> list[int]:
        return [self.run_sql("INSERT INTO users (issuer, subject, name) VALUES ('i', %s, %s) RETURNING id",
                             (f"s{n}", f"Коллега {n}"))[0]["id"] for n in range(count)]

    def test_most_popular_project_comes_first_with_its_numbers(self):
        quiet = self.shared_project(self.one, "Тихий", "Тихий проект")
        busy = self.shared_project(self.one, "Один человек", "Сто вопросов одного человека")
        wide = self.shared_project(self.one, "Отдел", "Десять человек по вопросу")
        self.ask(busy, self.id2, 100)
        for user_id in self.strangers(10):
            self.ask(wide, user_id, 1)
        cards = self.catalog(self.three)
        self.assertEqual([c["name"] for c in cards], ["Отдел", "Один человек", "Тихий"])
        self.assertEqual([(c["people"], c["questions"]) for c in cards], [(10, 10), (1, 100), (0, 0)])
        self.assertNotIn("score", cards[0])   # на карточке — числа, а не балл

    def test_more_questions_win_between_equal_audiences(self):
        first = self.shared_project(self.one, "Первый", "Первый проект")
        second = self.shared_project(self.one, "Второй", "Второй проект")
        for project, times in ((first, 1), (second, 5)):
            self.ask(project, self.id2, times)
            self.ask(project, self.id3, times)
        self.assertEqual([c["name"] for c in self.catalog(self.two)], ["Второй", "Первый"])

    def test_owner_questions_and_old_questions_do_not_count(self):
        project = self.shared_project(self.one, "Правила", "Правила отчётности")
        self.ask(project, self.id1, 7)                 # владелец проверяет проект
        self.ask(project, self.id2, 3, days_ago=31)    # старше окна в 30 дней
        self.ask(project, self.id3, 2, days_ago=29)
        (card,) = self.catalog(self.two)
        self.assertEqual((card["people"], card["questions"]), (1, 2))

    def test_newer_documents_break_a_tie(self):
        old = self.shared_project(self.one, "Старый", "Старый проект")
        new = self.shared_project(self.one, "Новый", "Новый проект")
        self.run_sql("UPDATE projects SET docs_changed_at = now() - interval '5 days' WHERE id = %s", (old,))
        self.assertEqual([c["id"] for c in self.catalog(self.two)], [new, old])

    def test_card_carries_what_the_catalog_shows(self):
        project = self.shared_project(self.one, "Правила", "Правила отчётности")
        self.add_person(self.one, project, "owner", user_id=self.id3)
        self.describe(self.one, project, "Правила отчётности", ["Когда сдавать отчёт?"])
        self.ask(project, self.id2, 2)
        (card,) = self.catalog(self.two)
        self.assertEqual({k: card[k] for k in ("name", "description", "examples", "audience", "role", "owners",
                                               "documents", "match")},
                         {"name": "Правила", "description": "Правила отчётности", "examples": ["Когда сдавать отчёт?"],
                          "audience": "all", "role": "user", "owners": ["user1", "Анна Третья"], "documents": 1,
                          "match": None})
        self.assertIsNotNone(card["docs_changed_at"])
        self.assertIsNotNone(card["asked_at"])
        self.assertEqual(self.catalog(self.one)[0]["role"], "owner")


if __name__ == "__main__":
    import unittest
    unittest.main()
