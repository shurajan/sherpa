#!/usr/bin/env bash
# Запуск Sherpa: PostgreSQL в Docker + веб-интерфейс (http://127.0.0.1:8000).
# Повторный запуск не плодит процессы. Лог сервера: .web.log, PID: .web.pid.
# Остановка: ./stop.sh
set -euo pipefail
cd "$(dirname "$0")"

PID_FILE=".web.pid"
LOG_FILE=".web.log"

# Порт: переменная окружения важнее .env — как в backend/sherpa/config.py
env_port="$(sed -n 's/^WEB_PORT=//p' .env 2>/dev/null | tail -1)"
PORT="${WEB_PORT:-${env_port:-8000}}"

# 1. Зависимости Python: пакет backend/ ставится в .venv в режиме разработки,
#    список зависимостей — в backend/pyproject.toml
if [ ! -x .venv/bin/python ]; then
  echo "==> Создаю .venv"
  python3 -m venv .venv
fi
if ! .venv/bin/python -c "import sherpa.main" 2>/dev/null; then
  echo "==> Ставлю зависимости"
  .venv/bin/pip install -q -e backend
fi

# 2. База
echo "==> PostgreSQL"
docker compose up -d || { echo "Не удалось запустить Docker. Запущен ли Docker Desktop?"; exit 1; }
for _ in $(seq 1 30); do
  if docker compose exec -T db pg_isready -U sherpa -q; then break; fi
  sleep 1
done
docker compose exec -T db pg_isready -U sherpa -q || { echo "База не готова за 30 с"; exit 1; }

# 3. Фронтенд: сборка, если dist нет или исходники свежее сборки
if [ ! -f frontend/dist/index.html ] || [ -n "$(find frontend/src frontend/index.html frontend/vite.config.ts frontend/package.json -newer frontend/dist/index.html 2>/dev/null | head -1)" ]; then
  echo "==> Сборка фронтенда"
  command -v npm >/dev/null 2>&1 || { echo "Нужен Node.js 20.19+ / 22.12+ с npm: https://nodejs.org"; exit 1; }
  (cd frontend && { [ -d node_modules ] || npm install --no-fund --no-audit; } && npm run build)
fi

# 4. Сервер
if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "Уже запущен (PID $(cat "$PID_FILE")): http://127.0.0.1:$PORT"
  exit 0
fi
echo "==> Веб-сервер"
nohup .venv/bin/python -m sherpa.main >"$LOG_FILE" 2>&1 &
echo $! >"$PID_FILE"

for _ in $(seq 1 30); do
  if curl -sf "http://127.0.0.1:$PORT/api/info" >/dev/null 2>&1; then
    echo "Готово: http://127.0.0.1:$PORT  (лог: $LOG_FILE). Проекты создаются в самом интерфейсе."
    exit 0
  fi
  if ! kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "Сервер упал при запуске, последние строки лога:"
    tail -5 "$LOG_FILE"
    exit 1
  fi
  sleep 1
done
echo "Сервер не ответил за 30 с — смотрите $LOG_FILE"
exit 1