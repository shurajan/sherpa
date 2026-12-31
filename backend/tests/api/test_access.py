"""Без входа API не отвечает: проверяется каждый адрес приложения. База не нужна."""
import re
import unittest

from sherpa import main
from sherpa.api.auth import SESSION_COOKIE
from tests.support import browser, install, sign_in

# Адреса входа — единственные, что отвечают без сессии
OPEN = {"/api/auth/info", "/api/auth/login", "/api/auth/callback", "/api/auth/logout"}


def addresses() -> list[tuple[str, str]]:
    """Все адреса API: (метод, путь с подставленными номерами)."""
    found = []
    for path, methods in main.app.openapi()["paths"].items():
        for method in methods:
            found.append((method.upper(), path))
    return found


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.idp = install(self)

    def test_every_address_is_listed(self):
        paths = {path for _, path in addresses()}
        self.assertTrue(OPEN <= paths)
        self.assertGreater(len(paths - OPEN), 10)
        self.assertTrue(all(path.startswith("/api/") for path in paths))

    def test_nothing_answers_without_sign_in(self):
        client = browser()
        for method, path in addresses():
            if path in OPEN:
                continue
            with self.subTest(method=method, path=path):
                answer = client.request(method, re.sub(r"\{\w+\}", "1", path))
                self.assertEqual(answer.status_code, 401)
                self.assertEqual(answer.json(), {"detail": "Нужно войти"})

    def test_unknown_session_is_refused(self):
        client = browser()
        client.cookies.set(SESSION_COOKIE, "made-up")
        for method, path in addresses():
            if path in OPEN:
                continue
            with self.subTest(method=method, path=path):
                self.assertEqual(client.request(method, re.sub(r"\{\w+\}", "1", path)).status_code, 401)

    def test_refusal_is_in_the_request_language(self):
        answer = browser().get("/api/projects", headers={"Accept-Language": "en"})
        self.assertEqual(answer.json(), {"detail": "Sign in to continue"})

    def test_api_description_pages_are_off(self):
        client = browser()
        for path in ("/docs", "/redoc", "/openapi.json"):
            with self.subTest(path=path):
                self.assertNotEqual(client.get(path).status_code, 200)

    def test_changing_request_from_another_site_is_refused(self):
        client = browser()
        sign_in(self.idp, client)
        for method, path in addresses():
            if method == "GET" or path in OPEN - {"/api/auth/logout"}:
                continue
            with self.subTest(method=method, path=path):
                answer = client.request(method, re.sub(r"\{\w+\}", "1", path), headers={"Origin": "http://evil.test"})
                self.assertEqual(answer.status_code, 403)
        self.assertEqual(client.get("/api/me").status_code, 200)   # и сессия на месте: выход тоже отклонён

    def test_own_site_and_reading_are_allowed(self):
        client = browser()
        sign_in(self.idp, client)
        self.assertEqual(client.get("/api/me", headers={"Origin": "http://evil.test"}).status_code, 200)
        self.assertEqual(client.post("/api/auth/logout", headers={"Origin": "http://testserver"}).status_code, 200)


if __name__ == "__main__":
    unittest.main()
