"""Настройки Sherpa. Три файла в корне репозитория, у каждого своё назначение:

    .env          только секреты: ключи моделей, секрет сервиса входа, адрес базы с паролем
    sherpa.toml   настройки приложения: порт, вход, поиск, каталог пространств, локальная модель
    models.toml   подключаемые модели: каталог моделей для ответов и модель эмбеддингов

Любого из файлов может не быть: тогда действуют значения по умолчанию. Переменная окружения
с именем настройки (WEB_PORT, MAX_STEPS, EMBED_MODEL…) важнее файла: так настройку меняют
на один запуск и так её задают тесты.

Ошибка в файле не мешает импорту: она попадает в PROBLEMS, а запуск сервера останавливает main().

python -m sherpa.config ИМЯ [ИМЯ…] печатает значения настроек, по строке на каждую: так их читает ./start.sh.
"""
import os
import sys
import tomllib
from pathlib import Path

from .errors import SpaceError

# Корень репозитория: backend/sherpa/config.py -> на два уровня выше пакета
ROOT = Path(__file__).resolve().parents[2]

# Что не так в файлах настроек. С непустым списком сервер не запускается.
PROBLEMS: list[SpaceError] = []

_TRUE = {"1", "true", "yes", "on"}


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        # Переменные окружения важнее файла
        os.environ.setdefault(key.strip(), value.strip())


def _read_toml(path: Path) -> dict:
    """Файл настроек как словарь. Нет файла — пусто; не читается — пусто и запись в PROBLEMS."""
    if not path.exists():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        PROBLEMS.append(SpaceError("settings.bad_file", file=path.name, error=str(e)))
        return {}


ENV_FILE = Path(os.environ.get("ENV_FILE") or ROOT / ".env")
_load_dotenv(ENV_FILE)

SETTINGS_FILE = Path(os.environ.get("SETTINGS_FILE") or ROOT / "sherpa.toml")
# Каталог моделей, из которых владельцы выбирают модель пространства, и модель эмбеддингов.
# Файла нет — модель одна, из LLM_*.
MODELS_FILE = Path(os.environ.get("MODELS_FILE") or ROOT / "models.toml")

_settings = _read_toml(SETTINGS_FILE)
# Настройки файла, которые прочитаны: остальные — опечатки, о них говорит _check_unknown
_known: set[tuple[str, str]] = set()


def _setting(env: str, section: str, key: str, default, kind: type = str):
    """Значение настройки: переменная окружения, затем sherpa.toml, затем значение по умолчанию."""
    _known.add((section, key))
    raw = os.environ.get(env, "").strip()
    if raw:
        if kind is bool:
            return raw.lower() in _TRUE
        try:
            return kind(raw)
        except ValueError:
            PROBLEMS.append(SpaceError("settings.bad_env", name=env))
            return default
    table = _settings.get(section, {})
    if not isinstance(table, dict) or key not in table:
        return default
    value = table[key]
    # Целое на месте дробного — обычная запись: hours = 12
    if kind is float and isinstance(value, int) and not isinstance(value, bool):
        value = float(value)
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        PROBLEMS.append(SpaceError("settings.bad_value", file=SETTINGS_FILE.name, name=f"{section}.{key}"))
        return default
    return value.strip() if kind is str else value


def _check_unknown() -> None:
    for section, table in _settings.items():
        keys = table if isinstance(table, dict) else {"": None}
        for key in keys:
            if (section, key) not in _known:
                PROBLEMS.append(SpaceError("settings.unknown", file=SETTINGS_FILE.name,
                                             name=f"{section}.{key}" if key else section))


# --- Секреты: только окружение и .env ---
# В адресе базы — пароль; значение по умолчанию подходит для базы из docker-compose.yml
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://sherpa:sherpa@localhost:5433/sherpa")

# --- Веб-сервер ---
WEB_PORT = _setting("WEB_PORT", "web", "port", 8000, int)
# Адрес, по которому Sherpa открывают в браузере: на него сервис входа возвращает пользователя.
# Не задан — берётся из самого запроса; за обратным прокси задавать обязательно.
PUBLIC_URL = _setting("PUBLIC_URL", "web", "public_url", "").rstrip("/")

# --- Модель для ответов без каталога ---
# Действуют, только пока нет models.toml: в каталоге у каждой модели свои адрес и ключ.
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "ollama")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen3:14b")


# --- Эмбеддинги: раздел [embeddings] в models.toml ---
def _embeddings() -> tuple[str, str, str]:
    """Адрес, ключ и имя модели эмбеддингов.

    Ключ называет api_key_env — имя переменной из .env. Без раздела [embeddings] или его полей
    берутся адрес и ключ модели для ответов без каталога и модель bge-m3.
    """
    table = _read_toml(MODELS_FILE).get("embeddings", {})
    if not isinstance(table, dict):
        PROBLEMS.append(SpaceError("settings.bad_value", file=MODELS_FILE.name, name="embeddings"))
        table = {}
    fields = {}
    for key in table:
        if key not in ("model", "base_url", "api_key_env"):
            PROBLEMS.append(SpaceError("settings.unknown", file=MODELS_FILE.name, name=f"embeddings.{key}"))
        elif not isinstance(table[key], str):
            PROBLEMS.append(SpaceError("settings.bad_value", file=MODELS_FILE.name, name=f"embeddings.{key}"))
        else:
            fields[key] = table[key].strip()
    base_url = os.environ.get("EMBED_BASE_URL") or fields.get("base_url") or LLM_BASE_URL
    model = os.environ.get("EMBED_MODEL") or fields.get("model") or "bge-m3"
    key_env = fields.get("api_key_env")
    if os.environ.get("EMBED_API_KEY"):
        api_key = os.environ["EMBED_API_KEY"]
    elif key_env:
        api_key = os.environ.get(key_env, "").strip()
        if not api_key:
            PROBLEMS.append(SpaceError("settings.no_key", file=MODELS_FILE.name, name="embeddings", env=key_env))
    else:
        # Свой сервер без названного ключа — локальный: ключ ему не нужен
        api_key = LLM_API_KEY if base_url == LLM_BASE_URL else "none"
    return base_url, api_key, model


EMBED_BASE_URL, EMBED_API_KEY, EMBED_MODEL = _embeddings()

# --- Загрузка, агент и поиск ---
# Предел суммарного размера файлов одного пространства при загрузке
MAX_UPLOAD_MB = _setting("MAX_UPLOAD_MB", "upload", "max_mb", 200, int)
# Сколько вызовов инструментов агент может сделать на один вопрос
MAX_STEPS = _setting("MAX_STEPS", "agent", "max_steps", 8, int)
# Сколько фрагментов поиск возвращает модели за один вызов
SEARCH_LIMIT = _setting("SEARCH_LIMIT", "search", "limit", 8, int)
# Сколько кандидатов берёт каждый из двух поисков до объединения
SEARCH_POOL = _setting("SEARCH_POOL", "search", "pool", 50, int)

# --- Каталог пространств ---
# Вес описания пространства в поиске по каталогу, от 0 до 1; остальное — вес документов.
# Описание говорит, о чём пространство по замыслу владельцев, поэтому весит больше.
CATALOG_ABOUT_WEIGHT = _setting("CATALOG_ABOUT_WEIGHT", "catalog", "about_weight", 0.7, float)
# Близость по смыслу ниже этой считается случайной. Зависит от модели эмбеддингов.
CATALOG_MIN_SIMILARITY = _setting("CATALOG_MIN_SIMILARITY", "catalog", "min_similarity", 0.4, float)
# Сколько лучших фрагментов по всем пространствам учитывает поиск по документам
CATALOG_CHUNKS = _setting("CATALOG_CHUNKS", "catalog", "chunks", 20, int)
# За сколько последних дней считается популярность пространства
POPULARITY_DAYS = _setting("POPULARITY_DAYS", "catalog", "popularity_days", 30, int)
# Совет модели в каталоге: какое пространство подходит вопросу. Каждый совет — вызов модели.
CATALOG_ADVICE = _setting("CATALOG_ADVICE", "catalog", "advice", True, bool)
# Сколько секунд ждать совета; дольше — каталог остаётся со списком без совета
ADVICE_TIMEOUT = _setting("ADVICE_TIMEOUT", "catalog", "advice_timeout", 30.0, float)

# --- Записи «вопрос — ответ» ---
# Запись с близостью по смыслу не ниже этой показывается владельцу как похожая, когда он отвечает
# на вопрос: дополнить её или сохранить новую. Зависит от модели эмбеддингов.
ANSWERS_SIMILAR_MIN = _setting("ANSWERS_SIMILAR_MIN", "answers", "similar_min", 0.6, float)

# --- Вход (OpenID Connect) ---
# Учебный сервис входа с пользователями от user1 до user5: только для разработки и тестов.
# Его запускает ./start.sh; адрес, клиент и секрет ниже по умолчанию берутся его.
OIDC_MOCK = _setting("OIDC_MOCK", "login", "mock", False, bool)
OIDC_MOCK_PORT = _setting("OIDC_MOCK_PORT", "login", "mock_port", 8001, int)
# Сервис входа организации: адрес (issuer) и идентификатор клиента, выданные для Sherpa
OIDC_ISSUER = _setting("OIDC_ISSUER", "login", "issuer", "") or (f"http://127.0.0.1:{OIDC_MOCK_PORT}" if OIDC_MOCK else "")
OIDC_CLIENT_ID = _setting("OIDC_CLIENT_ID", "login", "client_id", "") or ("sherpa" if OIDC_MOCK else "")
# Секрет клиента — только окружение и .env
OIDC_CLIENT_SECRET = os.environ.get("OIDC_CLIENT_SECRET") or ("sherpa-mock-secret" if OIDC_MOCK else "")
OIDC_SCOPES = _setting("OIDC_SCOPES", "login", "scopes", "openid profile email")
# Сколько часов живёт вход; после этого сервис входа спрашивают заново
SESSION_HOURS = _setting("SESSION_HOURS", "login", "session_hours", 12.0, float)

# --- Локальная модель: её поднимает ./start.sh, сервер этих настроек не читает ---
# Запускать ли llama-server под файл GGUF при каждом ./start.sh; разово — ./start.sh --model
LOCAL_MODEL = _setting("LOCAL_MODEL", "local_model", "enabled", False, bool)
# Файл модели; не задан — первый файл GGUF в папке models/
LOCAL_MODEL_GGUF = _setting("LOCAL_MODEL_GGUF", "local_model", "gguf", "")
# Имя модели на сервере; не задано — имя файла
LOCAL_MODEL_NAME = _setting("LOCAL_MODEL_NAME", "local_model", "name", "")
LOCAL_MODEL_PORT = _setting("LOCAL_MODEL_PORT", "local_model", "port", 8080, int)
# Размер контекста модели, токенов
LOCAL_MODEL_CONTEXT = _setting("LOCAL_MODEL_CONTEXT", "local_model", "context", 16384, int)
# Локальная модель эмбеддингов: поднимается, когда на её порт указывает адрес эмбеддингов
LOCAL_EMBED_GGUF = _setting("LOCAL_EMBED_GGUF", "local_model", "embed_gguf", "")
LOCAL_EMBED_PORT = _setting("LOCAL_EMBED_PORT", "local_model", "embed_port", 8081, int)

_check_unknown()


def _printed(value) -> str:
    """Значение настройки для ./start.sh: да и нет — как 1 и 0."""
    if isinstance(value, bool):
        return "1" if value else "0"
    return str(value)


if __name__ == "__main__":
    for problem in PROBLEMS:
        print(problem, file=sys.stderr)
    if PROBLEMS:
        raise SystemExit(1)
    for name in sys.argv[1:]:
        if not name.isupper() or name.startswith("_") or name not in globals():
            raise SystemExit(f"{name}?")
        print(_printed(globals()[name]))
