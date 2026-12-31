"""Проверка токена сервиса входа. Сеть и база не нужны: учебный сервис работает внутри процесса."""
import time
import unittest

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

import mock_oidc
from sherpa.auth import oidc
from sherpa.auth.oidc import LoginError
from tests.support import IDP_URL, Idp

USER = mock_oidc.USERS["user1"]


class VerifyTests(unittest.TestCase):
    def setUp(self):
        self.idp = Idp()
        self.client = self.idp.client()

    def token(self, **override) -> str:
        return self.idp.provider.id_token(USER, mock_oidc.CLIENT_ID, "n-1", **override)

    def test_valid_token(self):
        claims = self.client.verify(self.token(), "n-1")
        self.assertEqual(oidc.identity(claims), {
            "issuer": IDP_URL, "subject": "user1", "name": "user1", "email": "user1@sherpa.test",
            "email_verified": True,
        })

    def test_forged_signature(self):
        stranger = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        now = int(time.time())
        claims = {"iss": IDP_URL, "aud": mock_oidc.CLIENT_ID, "sub": "user1", "iat": now, "exp": now + 60,
                  "nonce": "n-1"}
        forged = self.idp.provider.sign(claims, key=stranger)   # номер ключа настоящий, подпись чужая
        with self.assertRaises(LoginError):
            self.client.verify(forged, "n-1")

    def test_changed_payload(self):
        head, _, signature = self.token().split(".")
        other = self.idp.provider.id_token(mock_oidc.USERS["user2"], mock_oidc.CLIENT_ID, "n-1").split(".")[1]
        with self.assertRaises(LoginError):
            self.client.verify(".".join([head, other, signature]), "n-1")

    def test_expired(self):
        past = int(time.time()) - 3600
        with self.assertRaises(LoginError):
            self.client.verify(self.token(iat=past - 300, exp=past), "n-1")

    def test_issued_for_another_client(self):
        with self.assertRaises(LoginError):
            self.client.verify(self.token(aud="another-app"), "n-1")

    def test_issued_by_another_service(self):
        with self.assertRaises(LoginError):
            self.client.verify(self.token(iss="http://evil.test"), "n-1")

    def test_issued_for_another_login(self):
        with self.assertRaises(LoginError):
            self.client.verify(self.token(), "n-2")
        with self.assertRaises(LoginError):
            self.client.verify(self.token(), "")

    def test_symmetric_and_unsigned_tokens_are_rejected(self):
        now = int(time.time())
        claims = {"iss": IDP_URL, "aud": mock_oidc.CLIENT_ID, "sub": "user1", "iat": now, "exp": now + 60,
                  "nonce": "n-1"}
        kid = self.idp.provider.kid
        for token in (jwt.encode(claims, "x" * 32, algorithm="HS256", headers={"kid": kid}),
                      jwt.encode(claims, None, algorithm="none", headers={"kid": kid})):
            with self.subTest(alg=jwt.get_unverified_header(token)["alg"]):
                with self.assertRaises(LoginError):
                    self.client.verify(token, "n-1")

    def test_garbage(self):
        for token in ("", "abc", "a.b.c"):
            with self.subTest(token=token), self.assertRaises(LoginError):
                self.client.verify(token, "n-1")

    def test_token_without_subject(self):
        now = int(time.time())
        token = self.idp.provider.sign({"iss": IDP_URL, "aud": mock_oidc.CLIENT_ID, "iat": now, "exp": now + 60,
                                        "nonce": "n-1"})
        with self.assertRaises(LoginError):
            self.client.verify(token, "n-1")

    def test_new_signing_key_is_picked_up(self):
        self.client.verify(self.token(), "n-1")
        provider = self.idp.provider
        provider.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        provider.kid = "rotated"
        self.assertEqual(self.client.verify(self.token(), "n-1")["sub"], "user1")


class MetadataTests(unittest.TestCase):
    def test_service_must_be_the_configured_one(self):
        idp = Idp()
        client = oidc.Client("http://other.test", "sherpa", "s",
                             fetch=lambda url, form, auth: idp.provider.metadata())
        with self.assertRaises(LoginError):
            client.metadata()

    def test_authorization_url_has_pkce_and_no_verifier(self):
        url = Idp().client().authorization_url("http://testserver/api/auth/callback", "st", "no", "verifier-123")
        self.assertTrue(url.startswith(f"{IDP_URL}/authorize?"))
        self.assertIn("code_challenge_method=S256", url)
        self.assertIn(f"code_challenge={oidc.challenge('verifier-123')}", url)
        self.assertNotIn("verifier-123", url)


class IdentityTests(unittest.TestCase):
    def test_name_falls_back(self):
        base = {"iss": "i", "sub": "42"}
        self.assertEqual(oidc.identity({**base, "name": " Анна ", "email": "A@Example.com"})["name"], "Анна")
        self.assertEqual(oidc.identity({**base, "preferred_username": "anna"})["name"], "anna")
        self.assertEqual(oidc.identity({**base, "email": "A@Example.com"}), {
            "issuer": "i", "subject": "42", "name": "A@Example.com", "email": "a@example.com",
            "email_verified": True,
        })
        self.assertEqual(oidc.identity(base), {"issuer": "i", "subject": "42", "name": "42", "email": None,
                                               "email_verified": True})

    def test_unverified_email_is_marked(self):
        claims = {"iss": "i", "sub": "42", "email": "a@example.com"}
        self.assertTrue(oidc.identity({**claims, "email_verified": True})["email_verified"])
        self.assertFalse(oidc.identity({**claims, "email_verified": False})["email_verified"])


if __name__ == "__main__":
    unittest.main()
