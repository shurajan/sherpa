"""Настройки: секреты из .env, приложение из sherpa.toml, модели из models.toml.

Файлы читаются при импорте sherpa.config, поэтому каждый случай — отдельный запуск
python -m sherpa.config: так же настройки читает ./start.sh.
"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
# Настройки, которые могли прийти из окружения того, кто запустил тесты
_OURS = ("WEB_PORT", "PUBLIC_URL", "MAX_", "SEARCH_", "CATALOG_", "POPULARITY_", "ADVICE_", "OIDC_", "SESSION_",
         "LOCAL_", "LLM_", "EMBED_", "DATABASE_URL", "ENV_FILE", "SETTINGS_FILE", "MODELS_FILE")


class SettingsCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def read(self, *names: str, env: str = "", settings: str | None = None, models: str | None = None,
             extra: dict | None = None) -> subprocess.CompletedProcess:
        (self.folder / ".env").write_text(env, encoding="utf-8")
        if settings is not None:
            (self.folder / "sherpa.toml").write_text(settings, encoding="utf-8")
        if models is not None:
            (self.folder / "models.toml").write_text(models, encoding="utf-8")
        clean = {k: v for k, v in os.environ.items() if not k.startswith(_OURS)}
        clean.update(ENV_FILE=str(self.folder / ".env"), SETTINGS_FILE=str(self.folder / "sherpa.toml"),
                     MODELS_FILE=str(self.folder / "models.toml"), **(extra or {}))
        return subprocess.run([sys.executable, "-m", "sherpa.config", *names], cwd=BACKEND, env=clean,
                              capture_output=True, text=True)

    def values(self, *names: str, **files) -> list[str]:
        done = self.read(*names, **files)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.split("\n")[:-1]

    def refused(self, *names: str, **files) -> str:
        done = self.read(*names, **files)
        self.assertEqual(done.returncode, 1, done.stdout)
        return done.stderr


class AppSettingsTests(SettingsCase):
    def test_defaults_without_any_file(self):
        self.assertEqual(self.values("WEB_PORT", "MAX_STEPS", "SEARCH_LIMIT", "OIDC_MOCK", "CATALOG_ADVICE",
                                     "SESSION_HOURS", "LOCAL_MODEL", "LOCAL_MODEL_GGUF"),
                         ["8000", "8", "8", "0", "1", "12.0", "0", ""])

    def test_values_come_from_sherpa_toml(self):
        settings = ('[web]\nport = 9000\npublic_url = "https://sherpa.example.local/"\n'
                    '[login]\nmock = true\nsession_hours = 2\n[search]\nlimit = 20\n'
                    '[catalog]\nadvice = false\nmin_similarity = 0.5\n[local_model]\nname = "google/gemma"\n')
        self.assertEqual(
            self.values("WEB_PORT", "PUBLIC_URL", "OIDC_MOCK", "SESSION_HOURS", "SEARCH_LIMIT", "CATALOG_ADVICE",
                        "CATALOG_MIN_SIMILARITY", "LOCAL_MODEL_NAME", settings=settings),
            ["9000", "https://sherpa.example.local", "1", "2.0", "20", "0", "0.5", "google/gemma"])

    def test_mock_login_brings_its_own_address_and_client(self):
        self.assertEqual(self.values("OIDC_ISSUER", "OIDC_CLIENT_ID", settings="[login]\nmock = true\nmock_port = 8111\n"),
                         ["http://127.0.0.1:8111", "sherpa"])

    def test_environment_variable_beats_the_file(self):
        self.assertEqual(self.values("SEARCH_LIMIT", "OIDC_MOCK", settings="[search]\nlimit = 20\n[login]\nmock = true\n",
                                     extra={"SEARCH_LIMIT": "5", "OIDC_MOCK": "0"}), ["5", "0"])

    def test_unknown_setting_is_refused(self):
        # Опечатка не должна молча оставить значение по умолчанию
        self.assertIn("search.limt", self.refused("SEARCH_LIMIT", settings="[search]\nlimt = 20\n"))
        self.assertIn("serch", self.refused("SEARCH_LIMIT", settings="[serch]\nlimit = 20\n"))

    def test_value_of_a_wrong_kind_is_refused(self):
        self.assertIn("search.limit", self.refused("SEARCH_LIMIT", settings='[search]\nlimit = "20"\n'))
        self.assertIn("login.mock", self.refused("OIDC_MOCK", settings="[login]\nmock = 1\n"))

    def test_broken_file_is_refused(self):
        self.assertIn("sherpa.toml", self.refused("WEB_PORT", settings="[web\nport = 1\n"))

    def test_unknown_name_is_refused(self):
        self.assertIn("NOPE", self.refused("NOPE"))


class SecretsTests(SettingsCase):
    def test_secrets_come_from_env_file(self):
        env = "# ключи\nOIDC_CLIENT_SECRET=s3cret\nDATABASE_URL=postgresql://u:p@db/sherpa\n"
        self.assertEqual(self.values("OIDC_CLIENT_SECRET", "DATABASE_URL", env=env),
                         ["s3cret", "postgresql://u:p@db/sherpa"])

    def test_client_secret_is_not_read_from_sherpa_toml(self):
        self.assertIn("login.client_secret", self.refused("OIDC_CLIENT_SECRET", settings='[login]\nclient_secret = "x"\n'))


class EmbeddingsTests(SettingsCase):
    MODELS = ('[[models]]\nid = "a"\nmodel = "a"\nbase_url = "http://localhost:1/v1"\n'
              '[embeddings]\nmodel = "BAAI/bge-m3"\nbase_url = "https://cloud.example/v1"\napi_key_env = "EMBED_KEY"\n')

    def test_defaults_without_models_toml(self):
        self.assertEqual(self.values("EMBED_MODEL", "EMBED_BASE_URL", "EMBED_API_KEY"),
                         ["bge-m3", "http://localhost:11434/v1", "ollama"])

    def test_embeddings_section_of_models_toml(self):
        self.assertEqual(self.values("EMBED_MODEL", "EMBED_BASE_URL", "EMBED_API_KEY", models=self.MODELS,
                                     env="EMBED_KEY=k-123\n"),
                         ["BAAI/bge-m3", "https://cloud.example/v1", "k-123"])

    def test_named_key_must_be_in_env_file(self):
        problem = self.refused("EMBED_MODEL", models=self.MODELS)
        self.assertIn("EMBED_KEY", problem)
        self.assertIn("models.toml", problem)

    def test_own_server_without_a_key_gets_no_key(self):
        # Ключ модели для ответов не уходит на чужой сервер
        models = '[embeddings]\nmodel = "bge-m3"\nbase_url = "http://127.0.0.1:8081/v1"\n'
        self.assertEqual(self.values("EMBED_API_KEY", models=models, extra={"LLM_API_KEY": "llm-key"}), ["none"])

    def test_unknown_field_is_refused(self):
        self.assertIn("embeddings.url", self.refused("EMBED_MODEL", models='[embeddings]\nurl = "x"\n'))

    def test_catalog_reads_the_same_file(self):
        from sherpa import models
        catalog = models.read(self.MODELS, {"EMBED_KEY": "k"})
        self.assertEqual([m.id for m in catalog], ["a"])


if __name__ == "__main__":
    unittest.main()
