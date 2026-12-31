"""Запуск учебного сервиса входа. Слушает только локальный адрес; порт — OIDC_MOCK_PORT, по умолчанию 8001."""
import os

import uvicorn

from . import CLIENT_ID, USERS, create_app


def main() -> None:
    port = int(os.environ.get("OIDC_MOCK_PORT", "8001"))
    issuer = f"http://127.0.0.1:{port}"
    print(f"Учебный сервис входа: {issuer}  (клиент: {CLIENT_ID}, пользователи: {', '.join(USERS)}). "
          "Только для разработки.", flush=True)
    uvicorn.run(create_app(issuer), host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
