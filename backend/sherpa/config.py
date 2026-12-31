"""Настройки: читаются из .env в корне проекта и из переменных окружения."""
import os
from pathlib import Path

# Корень репозитория: backend/sherpa/config.py -> на два уровня выше пакета
ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        # Переменные окружения важнее файла: удобно переключать модель на один запуск
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv(ROOT / ".env")

DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://sherpa:sherpa@localhost:5433/sherpa")

LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "ollama")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen3:14b")

EMBED_BASE_URL = os.environ.get("EMBED_BASE_URL", LLM_BASE_URL)
EMBED_API_KEY = os.environ.get("EMBED_API_KEY", LLM_API_KEY)
EMBED_MODEL = os.environ.get("EMBED_MODEL", "bge-m3")

# Предел суммарного размера файлов одного проекта при загрузке
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "200"))
MAX_STEPS = int(os.environ.get("MAX_STEPS", "8"))
SEARCH_LIMIT = int(os.environ.get("SEARCH_LIMIT", "8"))
SEARCH_POOL = int(os.environ.get("SEARCH_POOL", "50"))

# --- Вход (OpenID Connect) ---
# Учебный сервис входа с пользователями user1 и user2: только для разработки и тестов.
# Его запускает ./start.sh; адрес, клиент и секрет ниже по умолчанию берутся его.
OIDC_MOCK = os.environ.get("OIDC_MOCK", "").strip().lower() in {"1", "true", "yes", "on"}
OIDC_MOCK_PORT = int(os.environ.get("OIDC_MOCK_PORT", "8001"))
# Сервис входа организации: адрес (issuer), идентификатор и секрет клиента, выданные для Sherpa
OIDC_ISSUER = os.environ.get("OIDC_ISSUER") or (f"http://127.0.0.1:{OIDC_MOCK_PORT}" if OIDC_MOCK else "")
OIDC_CLIENT_ID = os.environ.get("OIDC_CLIENT_ID") or ("sherpa" if OIDC_MOCK else "")
OIDC_CLIENT_SECRET = os.environ.get("OIDC_CLIENT_SECRET") or ("sherpa-mock-secret" if OIDC_MOCK else "")
OIDC_SCOPES = os.environ.get("OIDC_SCOPES", "openid profile email")
# Адрес, по которому Sherpa открывают в браузере: на него сервис входа возвращает пользователя.
# Не задан — берётся из самого запроса; за обратным прокси задавать обязательно.
PUBLIC_URL = os.environ.get("PUBLIC_URL", "").rstrip("/")
# Сколько часов живёт вход; после этого сервис входа спрашивают заново
SESSION_HOURS = float(os.environ.get("SESSION_HOURS", "12"))
