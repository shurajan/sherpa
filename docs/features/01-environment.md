# 01. Окружение и запуск

| | |
|---|---|
| Статус | реализовано |
| Код | `docker-compose.yml`, `backend/pyproject.toml`, `backend/sherpa/config.py`, `backend/sherpa/storage/connection.py`, `backend/sherpa/storage/schema.sql`, `start.sh`, `stop.sh` |
| Зависит от | — |

## Зачем

Всё приложение поднимается на одной машине одной командой: PostgreSQL с pgvector в Docker, веб-сервер на Python, собранный фронтенд. Остальные features опираются на базу и настройки отсюда.

## Поведение

- `./start.sh` поднимает всё приложение, `./stop.sh` гасит. Повторный `./start.sh` не плодит процессы: если сервер жив, скрипт только сообщает адрес.
- Сервер запускается и с пустой базой: проекты создаются уже в интерфейсе ([05](05-project.md)).
- Схема базы создаётся при старте сервера и дополняется сама, если база создана старой версией.
- Настройки читаются из `.env` в корне и из переменных окружения; окружение важнее файла.

## Что нужно

- macOS, Python 3.10 или новее.
- Docker Desktop (или OrbStack, Colima) — для PostgreSQL с pgvector.
- Node.js 20.19+ или 22.12+ — для сборки фронтенда (`node --version`).
- Доступ к моделям: локально или по API ([02](02-models.md)).

## Запуск

```bash
cp .env.example .env    # настройте модели, см. 02
./start.sh              # поднять всё приложение
./stop.sh               # погасить веб-сервер и контейнер PostgreSQL
./stop.sh --keep-db     # погасить только веб-сервер
```

Что делает `start.sh`:

1. Создаёт `.venv`, если его нет, и ставит в него пакет `backend/` в режиме разработки (`pip install -e backend`), если он ещё не установлен. Зависимости перечислены в `backend/pyproject.toml`.
2. Запускает Docker, если он установлен, но не работает, и ждёт до 120 секунд, пока он ответит. Что запускать, подсказывает активный контекст `docker`; иначе берётся первый установленный: Docker Desktop, OrbStack, Colima.
3. Поднимает PostgreSQL (`docker compose up -d`) и ждёт готовности до 30 секунд.
4. Собирает фронтенд, если `frontend/dist` нет или исходники в `frontend/` свежее сборки.
5. Запускает веб-сервер в фоне и ждёт ответа `/api/info` до 30 секунд.

`stop.sh` гасит веб-сервер и контейнер базы, но сам Docker не закрывает: им могут пользоваться другие проекты.

Лог сервера — `.web.log`, PID — `.web.pid` (оба в `.gitignore`).

Ручной запуск без скриптов:

```bash
docker compose up -d
python3 -m venv .venv && .venv/bin/pip install -e backend
(cd frontend && npm install && npm run build)
.venv/bin/python -m sherpa.main     # http://127.0.0.1:8000
```

## Как устроено

**База.** Образ `pgvector/pgvector:pg17`, порт 5433 на хосте (чтобы не конфликтовать с локальным PostgreSQL), данные в томе `sherpa_pg` — переживают `docker compose down`.

**Схема** (`backend/sherpa/storage/schema.sql`): таблицы `projects`, `glossary`, `documents`, `chunks`, `conversations`, `query_log`. Все команды идемпотентны (`IF NOT EXISTS`), `storage.connection.init_schema` выполняет файл при каждом старте сервера. Для баз, созданных до появления проектов, схема добавляет недостающие колонки, а `init_schema` оформляет уже загруженные документы как проект «Корпус» — эмбеддинги пересчитывать не нужно.

**Настройки** (`backend/sherpa/config.py`). Файл `.env` разбирается построчно как `КЛЮЧ=значение`; кавычки и комментарии в конце строки не поддерживаются.

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `DATABASE_URL` | `postgresql://sherpa:sherpa@localhost:5433/sherpa` | Подключение к базе |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | Ollama, `qwen3:14b` | LLM, см. [02](02-models.md) |
| `EMBED_BASE_URL`, `EMBED_API_KEY`, `EMBED_MODEL` | как у LLM, `bge-m3` | Эмбеддинги, см. [02](02-models.md) |
| `WEB_PORT` | `8000` | Порт веб-сервера |
| `MAX_UPLOAD_MB` | `200` | Предел суммарного размера файлов одной загрузки, см. [05](05-project.md) |
| `MAX_STEPS` | `8` | Сколько вызовов инструментов агент делает на вопрос, см. [07](07-agent.md) |
| `SEARCH_LIMIT` | `8` (в `.env.example` — `20`) | Сколько фрагментов поиск отдаёт модели, см. [06](06-search.md) |
| `SEARCH_POOL` | `50` | Сколько кандидатов берёт каждый из двух поисков |

## Проверка

```bash
.venv/bin/python -m unittest discover -s backend/tests -t backend -v   # юнит-тесты: база и модели не нужны
(cd frontend && npm run typecheck)                                      # типы фронтенда
```

Посмотреть данные в базе:

```bash
docker compose exec db psql -U sherpa -c "SELECT name, created_at, embed_model FROM projects"
docker compose exec db psql -U sherpa -c "SELECT id, path, left(text, 60) FROM chunks ORDER BY doc_id, seq"
```

## Если что-то не работает

| Симптом | Причина |
|---|---|
| «Не найдена команда docker» | Docker не установлен: нужен Docker Desktop, OrbStack или Colima |
| «Docker не ответил за 120 с» | Docker запускается дольше обычного или ждёт действия в своём окне: дождитесь и повторите `./start.sh` |
| «Не удалось поднять контейнер базы» | Ошибка `docker compose up -d`: её текст — строкой выше; чаще всего занят порт 5433 |
| «База недоступна» в интерфейсе | Не запущен контейнер: `docker compose up -d` |
| Сервер не поднялся | Смотрите `.web.log`: занят порт, не установлены зависимости |
| «Фронтенд не собран» на главной странице | `cd frontend && npm install && npm run build`, затем перезапуск сервера |

## Ограничения

- Одна машина, без отказоустойчивости; сервер слушает только `127.0.0.1`.
- `stop.sh` останавливает процесс по номеру из `.web.pid` и не проверяет, что это сервер Sherpa: устаревший файл после перезагрузки машины лучше удалить вручную.
