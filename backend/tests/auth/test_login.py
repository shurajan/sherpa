"""Вход целиком: уход на сервис входа, возврат с кодом, сессия, выход. Сеть и база не нужны."""
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import rsa

from sherpa import config
from sherpa.api.auth import LOGIN_COOKIE, SESSION_COOKIE
from tests.support import IDP_URL, MemoryStore, browser, install, sign_in


class LoginTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.idp = install(self, self.store)
        self.browser = browser()

    def assertFailed(self, response):
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["location"], "http://testserver/?login=failed")
        self.assertEqual(self.store.sessions, {})
        self.assertEqual(self.browser.get("/api/me").status_code, 401)

    def test_sign_in(self):
        self.assertEqual(self.browser.get("/api/me").status_code, 401)
        back = sign_in(self.idp, self.browser, "user1")
        self.assertEqual((back.status_code, back.headers["location"]), (302, "http://testserver/"))
        cookie = back.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=lax", cookie)
        self.assertEqual(self.browser.get("/api/me").json(), {"id": 1, "name": "user1", "email": "user1@sherpa.test"})
        self.assertEqual(self.store.logins, {})   # начатый вход использован и забыт

    def test_users_are_different_and_stable(self):
        other = browser()
        sign_in(self.idp, self.browser, "user1")
        sign_in(self.idp, other, "user2")
        again = browser()
        sign_in(self.idp, again, "user1")
        self.assertEqual(self.browser.get("/api/me").json()["id"], again.get("/api/me").json()["id"])
        self.assertNotEqual(self.browser.get("/api/me").json()["id"], other.get("/api/me").json()["id"])

    def test_token_is_not_in_the_browser(self):
        back = sign_in(self.idp, self.browser)
        self.assertNotIn("id_token", back.text + str(back.headers))
        self.assertEqual(set(self.browser.cookies.keys()), {SESSION_COOKIE})

    def test_foreign_state(self):
        start = self.browser.get("/api/auth/login")
        back = self.idp.choose(start.headers["location"], "user1")
        code = back.split("code=")[1].split("&")[0]
        self.assertFailed(self.browser.get(f"/api/auth/callback?code={code}&state=someone-elses"))

    def test_callback_in_another_browser(self):
        """Возврат с кодом пришёл не в тот браузер, который начинал вход: так подсовывают чужую учётную запись."""
        start = browser().get("/api/auth/login")
        back = self.idp.choose(start.headers["location"], "user1")
        self.assertFailed(self.browser.get(back[len("http://testserver"):]))

    def test_callback_cannot_be_replayed(self):
        start = self.browser.get("/api/auth/login")
        back = self.idp.choose(start.headers["location"], "user1")[len("http://testserver"):]
        state = self.browser.cookies[LOGIN_COOKIE]
        self.assertEqual(self.browser.get(back).headers["location"], "http://testserver/")
        self.browser.post("/api/auth/logout")
        self.browser.cookies.set(LOGIN_COOKIE, state)
        self.assertFailed(self.browser.get(back))

    def test_forged_token(self):
        provider = self.idp.provider
        stranger = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        real = provider.sign
        with patch.object(provider, "sign", lambda claims, **_: real(claims, key=stranger)):
            self.assertFailed(sign_in(self.idp, self.browser))

    def test_expired_token(self):
        provider = self.idp.provider
        real = provider.id_token
        past = int(time.time()) - 3600
        with patch.object(provider, "id_token", lambda *a, **k: real(*a, **k, iat=past - 60, exp=past)):
            self.assertFailed(sign_in(self.idp, self.browser))

    def test_service_refused(self):
        self.browser.get("/api/auth/login")
        self.assertFailed(self.browser.get("/api/auth/callback?error=access_denied&state=x"))

    def test_service_is_down(self):
        def down(url, form, auth):
            from sherpa.auth.oidc import LoginError
            raise LoginError("нет связи")

        from sherpa import main
        main.app.state.auth.client.fetch = down
        self.assertFailed(self.browser.get("/api/auth/login"))

    def test_sign_out(self):
        sign_in(self.idp, self.browser)
        answer = self.browser.post("/api/auth/logout")
        self.assertEqual(answer.json(), {"ok": True})
        self.assertEqual(self.store.sessions, {})
        self.assertEqual(self.browser.get("/api/me").status_code, 401)

    def test_stolen_cookie_is_useless_after_sign_out(self):
        sign_in(self.idp, self.browser)
        token = self.browser.cookies[SESSION_COOKIE]
        self.browser.post("/api/auth/logout")
        thief = browser()
        thief.cookies.set(SESSION_COOKIE, token)
        self.assertEqual(thief.get("/api/me").status_code, 401)

    def test_redirect_goes_to_the_service_with_our_address(self):
        location = self.browser.get("/api/auth/login").headers["location"]
        self.assertTrue(location.startswith(f"{IDP_URL}/authorize?"))
        self.assertIn("redirect_uri=http%3A%2F%2Ftestserver%2Fapi%2Fauth%2Fcallback", location)

    def test_public_url_setting_wins_and_makes_cookie_secure(self):
        with patch.object(config, "PUBLIC_URL", "https://sherpa.example"):
            start = self.browser.get("/api/auth/login")
        self.assertIn("redirect_uri=https%3A%2F%2Fsherpa.example%2Fapi%2Fauth%2Fcallback", start.headers["location"])
        self.assertIn("Secure", start.headers["set-cookie"])

    def test_login_screen_learns_about_the_mock_service(self):
        self.assertEqual(self.browser.get("/api/auth/info").json(), {"mock": True})


if __name__ == "__main__":
    unittest.main()
