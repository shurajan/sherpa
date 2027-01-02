"""Общие пространства: люди пространства и приглашения, поиск людей, вопросы без ответа, популярность.
Нужна база: см. tests.support.DbCase."""
from sherpa.auth.store import Store
from tests.support import DbCase, browser, sign_in

NOT_FOUND, REFUSED = 404, 403


class OpeningTests(DbCase):
    def test_new_space_is_private_and_owned_by_its_creator(self):
        space = self.new_space(self.one, "Правила")
        access = self.one.get(f"/api/spaces/{space}/access").json()
        self.assertEqual(access["audience"], "private")
        self.assertEqual([(m["name"], m["role"], m["me"]) for m in access["members"]], [("user1", "owner", True)])

    def test_space_opens_only_with_description_and_documents(self):
        space = self.new_space(self.one, "Правила")
        refused = self.one.put(f"/api/spaces/{space}/audience", json={"audience": "all"})
        self.assertEqual(refused.status_code, 400)
        self.assertIn("сохраните его описание в разделе «О пространстве»", refused.json()["detail"])
        self.describe(self.one, space, "Правила отчётности")
        refused = self.one.put(f"/api/spaces/{space}/audience", json={"audience": "all"})
        self.assertIn("хотя бы один документ", refused.json()["detail"])
        self.add_document(space, "a.md", "Текст.")
        self.open_space(self.one, space, "all")
        self.assertEqual([p["id"] for p in self.catalog(self.two)], [space])

    def test_shared_space_keeps_its_description(self):
        space = self.shared_space(self.one, "Правила", "Правила отчётности")
        refused = self.one.put(f"/api/spaces/{space}/about", json={"description": "  ", "examples": []})
        self.assertEqual(refused.status_code, 400)
        self.assertEqual(self.one.get(f"/api/spaces/{space}/about").json()["description"], "Правила отчётности")

    def test_description_is_saved_without_a_vector_when_embeddings_are_down(self):
        space = self.new_space(self.one, "Правила")
        self.embedder.broken = True
        saved = self.describe(self.one, space, "Правила отчётности", ["Когда сдавать отчёт?", "  "])
        self.assertEqual((saved["description"], saved["examples"], saved["by_meaning"]),
                         ("Правила отчётности", ["Когда сдавать отчёт?"], False))
        self.embedder.broken = False
        self.assertTrue(self.describe(self.one, space, "Правила отчётности")["by_meaning"])

    def test_about_page_is_for_everyone_who_sees_the_space(self):
        space = self.shared_space(self.one, "Правила", "Правила отчётности")
        about = self.two.get(f"/api/spaces/{space}/about").json()
        self.assertEqual((about["description"], about["owners"], about["audience"]),
                         ("Правила отчётности", ["user1"], "all"))
        self.assertNotIn("members", about)


class PeopleTests(DbCase):
    def setUp(self):
        super().setUp()
        self.space = self.shared_space(self.one, "Правила", "Правила отчётности", audience="listed")

    def members(self, client=None) -> list[tuple]:
        people = (client or self.one).get(f"/api/spaces/{self.space}/access").json()["members"]
        return [(m["name"] or m["email"], m["role"], m["pending"]) for m in people]

    def test_named_person_sees_the_space_and_others_do_not(self):
        self.assertEqual(self.catalog(self.two), [])
        self.add_person(self.one, self.space, "user", user_id=self.id2)
        self.assertEqual([p["id"] for p in self.catalog(self.two)], [self.space])
        self.assertEqual(self.two.get(f"/api/spaces/{self.space}/documents").status_code, 200)
        self.assertEqual(self.catalog(self.three), [])
        self.assertEqual(self.three.get(f"/api/spaces/{self.space}/documents").status_code, NOT_FOUND)

    def test_named_person_loses_access_when_the_space_is_closed(self):
        self.add_person(self.one, self.space, "user", user_id=self.id2)
        self.open_space(self.one, self.space, "private")
        self.assertEqual(self.two.get(f"/api/spaces/{self.space}/about").status_code, NOT_FOUND)
        self.assertIn(("user2", "user", False), self.members())   # запись остаётся: доступ вернётся с открытием

    def test_person_is_added_by_email_at_once_if_already_signed_in(self):
        self.add_person(self.one, self.space, "user", email="USER2@sherpa.test")
        self.assertIn(("user2", "user", False), self.members())
        self.assertEqual(len(self.catalog(self.two)), 1)

    def test_invitation_waits_for_the_first_sign_in(self):
        with self.subTest("до первого входа"):
            self.run_sql("DELETE FROM users WHERE id = %s", (self.id3,))   # user3 в Sherpa ещё не входил
            self.add_person(self.one, self.space, "user", email="user3@sherpa.test")
            self.assertIn(("user3@sherpa.test", "user", True), self.members())
        with self.subTest("после входа"):
            late = browser()
            sign_in(self.idp, late, "user3")
            self.assertEqual([p["id"] for p in self.catalog(late)], [self.space])
            self.assertIn(("Анна Третья", "user", False), self.members())

    def test_unverified_email_does_not_take_an_invitation(self):
        self.run_sql("DELETE FROM users WHERE id = %s", (self.id3,))
        self.add_person(self.one, self.space, "owner", email="user3@sherpa.test")
        store = Store(session_hours=1)
        who = {"issuer": "http://other", "subject": "x", "name": "Самозванец", "email": "user3@sherpa.test"}
        store.sign_in({**who, "email_verified": False})
        self.assertIn(("user3@sherpa.test", "owner", True), self.members())

    def test_same_person_is_not_added_twice(self):
        self.add_person(self.one, self.space, "user", user_id=self.id2)
        for body in ({"role": "owner", "user_id": self.id2}, {"role": "user", "email": "user2@sherpa.test"}):
            answer = self.one.post(f"/api/spaces/{self.space}/people", json=body)
            self.assertEqual((answer.status_code, answer.json()["detail"]), (400, "Этот человек уже есть в пространстве"))
        self.add_person(self.one, self.space, "user", email="new@sherpa.test")
        again = self.one.post(f"/api/spaces/{self.space}/people", json={"role": "user", "email": "New@sherpa.test"})
        self.assertEqual(again.status_code, 400)

    def test_bad_email_and_unknown_person_are_refused(self):
        bad = self.one.post(f"/api/spaces/{self.space}/people", json={"role": "user", "email": "не адрес"})
        self.assertEqual(bad.status_code, 400)
        unknown = self.one.post(f"/api/spaces/{self.space}/people", json={"role": "user", "user_id": 999})
        self.assertEqual(unknown.status_code, NOT_FOUND)

    def test_second_owner_of_a_private_space_sees_and_fills_it(self):
        self.open_space(self.one, self.space, "private")
        self.add_person(self.one, self.space, "owner", user_id=self.id3)
        self.assertEqual([(p["id"], p["role"]) for p in self.three.get("/api/spaces").json()],
                         [(self.space, "owner")])
        self.assertEqual(self.three.put(f"/api/spaces/{self.space}/note",
                                        files={"file": ("n.txt", b"note")}).status_code, 200)

    def test_role_change_takes_effect_with_the_next_request(self):
        people = self.add_person(self.one, self.space, "owner", user_id=self.id3)
        person = next(m["id"] for m in people if m["user_id"] == self.id3)
        self.assertEqual(self.three.get(f"/api/spaces/{self.space}/access").status_code, 200)
        changed = self.one.patch(f"/api/spaces/{self.space}/people/{person}", json={"role": "user"})
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.three.get(f"/api/spaces/{self.space}/access").status_code, REFUSED)
        self.assertEqual(self.three.delete(f"/api/spaces/{self.space}").status_code, REFUSED)
        self.assertEqual(self.three.get(f"/api/spaces/{self.space}/documents").status_code, 200)
        self.one.delete(f"/api/spaces/{self.space}/people/{person}")
        self.assertEqual(self.three.get(f"/api/spaces/{self.space}/documents").status_code, NOT_FOUND)

    def test_last_owner_cannot_leave_or_be_demoted(self):
        me = self.one.get(f"/api/spaces/{self.space}/access").json()["members"][0]["id"]
        for answer in (self.one.delete(f"/api/spaces/{self.space}/people/{me}"),
                       self.one.patch(f"/api/spaces/{self.space}/people/{me}", json={"role": "user"})):
            self.assertEqual(answer.status_code, 400)
            self.assertIn("хотя бы один владелец", answer.json()["detail"])
        # Приглашённый, но не входивший владелец пространством распорядиться не может — он не в счёт
        self.add_person(self.one, self.space, "owner", email="later@sherpa.test")
        self.assertEqual(self.one.delete(f"/api/spaces/{self.space}/people/{me}").status_code, 400)
        self.assertEqual(self.members()[0], ("user1", "owner", False))

    def test_owner_leaves_when_another_owner_stays(self):
        people = self.add_person(self.one, self.space, "owner", user_id=self.id3)
        me = next(m["id"] for m in people if m["me"])
        self.assertEqual(self.one.delete(f"/api/spaces/{self.space}/people/{me}").status_code, 200)
        self.assertEqual(self.one.get(f"/api/spaces/{self.space}/about").status_code, NOT_FOUND)
        self.assertEqual(self.members(self.three), [("Анна Третья", "owner", False)])
        # Любой владелец может убрать другого — в том числе создателя пространства; пространство остаётся
        self.assertEqual(self.run_sql("SELECT created_by FROM spaces WHERE id = %s", (self.space,)),
                         [{"created_by": self.id1}])

    def test_people_of_another_space_are_out_of_reach(self):
        other = self.new_space(self.two, "Чужой")
        theirs = self.two.get(f"/api/spaces/{other}/access").json()["members"][0]["id"]
        self.add_person(self.two, other, "owner", user_id=self.id3)
        answer = self.one.delete(f"/api/spaces/{self.space}/people/{theirs}")
        self.assertEqual(answer.status_code, NOT_FOUND)
        self.assertEqual(len(self.two.get(f"/api/spaces/{other}/access").json()["members"]), 2)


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
    """Очередь владельца: вопросы, которые люди задали владельцам пространств (фича 23, этап 9)."""

    def setUp(self):
        super().setUp()
        self.space = self.shared_space(self.one, "Правила", "Правила отчётности")
        self.add_person(self.one, self.space, "owner", user_id=self.id3)

    def unanswered(self, client=None) -> list[dict]:
        answer = (client or self.one).get("/api/unanswered")
        self.assertEqual(answer.status_code, 200, answer.text)
        return answer.json()

    def waiting(self, client=None) -> int:
        """Сколько вопросов ждут владельца: число на пространстве в списке пространств."""
        spaces = (client or self.one).get("/api/spaces").json()
        return next(p["unanswered"] for p in spaces if p["id"] == self.space)

    def close(self, client, question_id: int, space: int | None = None):
        return client.post(f"/api/spaces/{space or self.space}/unanswered/{question_id}/dismiss")

    def test_only_questions_to_the_owners_reach_them(self):
        """Путь к владельцам один — «Спросить владельца». Вопрос модели, даже без ответа в документах,
        к ним не попадает."""
        self.log_question(self.space, self.id2, "без источника")
        self.log_question(self.space, self.id2, "с источником", sources=[{"id": 1, "title": "Документ"}])
        self.assertEqual((self.unanswered(), self.waiting()), ([], 0))
        sent = self.two.post(f"/api/spaces/{self.space}/questions",
                             json={"question": " Как получить LEI в Швейцарии? ", "context": " Спрашивал схему. "})
        self.assertEqual(sent.status_code, 200, sent.text)
        (found,) = self.unanswered()
        self.assertEqual((found["id"], found["question"], found["context"]),
                         (sent.json()["id"], "Как получить LEI в Швейцарии?", "Спрашивал схему."))
        self.assertEqual(self.waiting(), 1)

    def test_question_names_its_space_and_asker_and_nothing_of_the_dialog(self):
        """Владелец видит только то, что человек отправил: вопрос, контекст и кто спросил.
        Вопросов модели, её ответов и источников в очереди нет: диалог личный."""
        self.log_question(self.space, self.id2, "вопрос модели", sources=[{"id": 1, "title": "Документ"}])
        self.owner_question(self.space, self.id2, "вопрос владельцу", "контекст")
        (question,) = self.unanswered()
        self.assertEqual(set(question), {"id", "space_id", "space_name", "created_at", "question", "context", "asker"})
        self.assertEqual((question["space_id"], question["space_name"]), (self.space, "Правила"))
        self.assertEqual(question["asker"], {"name": "user2", "email": "user2@sherpa.test"})
        self.assertNotIn("вопрос модели", str(question))

    def test_context_may_be_empty(self):
        self.owner_question(self.space, self.id2, "без диалога")
        self.assertIsNone(self.unanswered()[0]["context"])

    def test_one_list_for_all_owned_spaces_earliest_first(self):
        second = self.shared_space(self.one, "Отпуска", "Отпуска и больничные")
        theirs = self.shared_space(self.two, "Чужой", "Другое")
        late = self.owner_question(self.space, self.id2, "поздний")
        early = self.owner_question(second, self.id2, "ранний", days_ago=3)
        middle = self.owner_question(self.space, self.id2, "средний", days_ago=1)
        self.owner_question(theirs, self.id3, "в чужом пространстве")
        found = self.unanswered()
        self.assertEqual([q["id"] for q in found], [early, middle, late])
        self.assertEqual([q["space_name"] for q in found], ["Отпуска", "Правила", "Правила"])
        # Каждый видит вопросы только своих пространств; пользователь пространства и посторонний — ничего
        self.assertEqual([q["question"] for q in self.unanswered(self.two)], ["в чужом пространстве"])
        self.assertEqual([q["id"] for q in self.unanswered(self.three)], [middle, late])

    def test_waiting_number_is_for_owners_only(self):
        self.owner_question(self.space, self.id2)
        self.assertEqual((self.waiting(), self.waiting(self.three), self.waiting(self.two)), (1, 1, 0))
        self.assertNotIn("unanswered", self.one.get(f"/api/spaces/{self.space}/access").json())

    def test_closed_question_leaves_the_list_for_every_owner(self):
        first = self.owner_question(self.space, self.id2, "первый")
        rude = self.owner_question(self.space, self.id2, "ерунда")
        self.assertEqual(self.waiting(), 2)
        self.assertEqual(self.close(self.three, first).status_code, 200)
        self.assertEqual(self.close(self.one, rude).status_code, 200)
        self.assertEqual((self.unanswered(), self.unanswered(self.three), self.waiting()), ([], [], 0))
        self.assertEqual(self.close(self.one, first).status_code, NOT_FOUND)       # закрыт: закрывать нечего
        closed = self.run_sql("SELECT id, resolution, resolved_by, answer_id FROM owner_questions ORDER BY id")
        self.assertEqual([(r["id"], r["resolution"], r["resolved_by"], r["answer_id"]) for r in closed],
                         [(first, "dismissed", self.id3, None), (rude, "dismissed", self.id1, None)])

    def test_question_of_another_space_cannot_be_closed_here(self):
        other = self.shared_space(self.two, "Чужой", "Другое")
        question = self.owner_question(other, self.id3)
        self.assertEqual(self.close(self.one, question).status_code, NOT_FOUND)
        self.assertEqual(self.close(self.one, question, space=other).status_code, REFUSED)   # не владелец
        self.assertEqual(len(self.unanswered(self.two)), 1)

    def test_space_user_cannot_close_a_question(self):
        question = self.owner_question(self.space, self.id2)
        self.assertEqual(self.close(self.two, question).status_code, REFUSED)
        self.assertEqual(self.unanswered(self.two), [])
        self.assertEqual(self.waiting(), 1)

    def test_deleted_space_takes_its_questions(self):
        self.owner_question(self.space, self.id2)
        self.assertEqual(self.one.delete(f"/api/spaces/{self.space}").status_code, 200)
        self.assertEqual(self.unanswered(self.three), [])
        self.assertEqual(self.run_sql("SELECT count(*) AS n FROM owner_questions")[0]["n"], 0)


class PopularityTests(DbCase):
    def ask(self, space: int, user_id: int, times: int, days_ago: float = 0):
        for _ in range(times):
            self.log_question(space, user_id, sources=[{"id": 1}], days_ago=days_ago)

    def strangers(self, count: int) -> list[int]:
        return [self.run_sql("INSERT INTO users (issuer, subject, name) VALUES ('i', %s, %s) RETURNING id",
                             (f"s{n}", f"Коллега {n}"))[0]["id"] for n in range(count)]

    def test_most_popular_space_comes_first_with_its_numbers(self):
        quiet = self.shared_space(self.one, "Тихий", "Тихое пространство")
        busy = self.shared_space(self.one, "Один человек", "Сто вопросов одного человека")
        wide = self.shared_space(self.one, "Отдел", "Десять человек по вопросу")
        self.ask(busy, self.id2, 100)
        for user_id in self.strangers(10):
            self.ask(wide, user_id, 1)
        cards = self.catalog(self.three)
        self.assertEqual([c["name"] for c in cards], ["Отдел", "Один человек", "Тихий"])
        self.assertEqual([(c["people"], c["questions"]) for c in cards], [(10, 10), (1, 100), (0, 0)])
        self.assertNotIn("score", cards[0])   # на карточке — числа, а не балл

    def test_more_questions_win_between_equal_audiences(self):
        first = self.shared_space(self.one, "Первый", "Первое пространство")
        second = self.shared_space(self.one, "Второй", "Второе пространство")
        for space, times in ((first, 1), (second, 5)):
            self.ask(space, self.id2, times)
            self.ask(space, self.id3, times)
        self.assertEqual([c["name"] for c in self.catalog(self.two)], ["Второй", "Первый"])

    def test_owner_questions_and_old_questions_do_not_count(self):
        space = self.shared_space(self.one, "Правила", "Правила отчётности")
        self.ask(space, self.id1, 7)                 # владелец проверяет пространство
        self.ask(space, self.id2, 3, days_ago=31)    # старше окна в 30 дней
        self.ask(space, self.id3, 2, days_ago=29)
        (card,) = self.catalog(self.two)
        self.assertEqual((card["people"], card["questions"]), (1, 2))

    def test_newer_documents_break_a_tie(self):
        old = self.shared_space(self.one, "Старый", "Старое пространство")
        new = self.shared_space(self.one, "Новый", "Новое пространство")
        self.run_sql("UPDATE spaces SET docs_changed_at = now() - interval '5 days' WHERE id = %s", (old,))
        self.assertEqual([c["id"] for c in self.catalog(self.two)], [new, old])

    def test_card_carries_what_the_catalog_shows(self):
        space = self.shared_space(self.one, "Правила", "Правила отчётности")
        self.add_person(self.one, space, "owner", user_id=self.id3)
        self.describe(self.one, space, "Правила отчётности", ["Когда сдавать отчёт?"])
        self.ask(space, self.id2, 2)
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
