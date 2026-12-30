#!/usr/bin/env bash
# Запуск Sherpa: PostgreSQL в Docker + веб-интерфейс (http://127.0.0.1:8000).
# Если Docker не запущен, скрипт запускает его сам и ждёт готовности.
# Повторный запуск не плодит процессы. Лог сервера: .web.log, PID: .web.pid.
# Остановка: ./stop.sh
set -euo pipefail
cd "$(dirname "$0")"

PID_FILE=".web.pid"
LOG_FILE=".web.log"

# Порт: переменная окружения важнее .env — как в backend/sherpa/config.py
env_port="$(sed -n 's/^WEB_PORT=//p' .env 2>/dev/null | tail -1)"
PORT="${WEB_PORT:-${env_port:-8000}}"

# Сколько секунд ждать, пока запущенный Docker начнёт отвечать
DOCKER_WAIT=120

# Запускает Docker и ждёт, пока он ответит. Какой именно — подсказывает активный контекст docker,
# иначе берётся первый установленный: Docker Desktop, OrbStack, Colima.
start_docker() {
  command -v docker >/dev/null 2>&1 || {
    echo "Не найдена команда docker. Установите Docker Desktop, OrbStack или Colima."
    return 1
  }
  local runtime=""
  case "$(docker context show 2>/dev/null)" in
    orbstack) runtime="OrbStack" ;;
    colima*) runtime="Colima" ;;
    desktop-linux) runtime="Docker" ;;
  esac
  if [ -z "$runtime" ]; then
    if open -Ra Docker 2>/dev/null; then runtime="Docker"
    elif open -Ra OrbStack 2>/dev/null; then runtime="OrbStack"
    elif command -v colima >/dev/null 2>&1; then runtime="Colima"
    fi
  fi
  case "$runtime" in
    Docker)
      echo "==> Docker не запущен: запускаю Docker Desktop"
      open -ga Docker || return 1
      ;;
    OrbStack)
      echo "==> Docker не запущен: запускаю OrbStack"
      open -ga OrbStack || return 1
      ;;
    Colima)
      echo "==> Docker не запущен: запускаю Colima"
      colima start || return 1
      ;;
    *)
      echo "Docker не запущен, и запустить его автоматически не получилось. Запустите Docker и повторите ./start.sh."
      return 1
      ;;
  esac
  for _ in $(seq 1 "$DOCKER_WAIT"); do
    if docker info >/dev/null 2>&1; then return 0; fi
    sleep 1
  done
  echo "Docker не ответил за $DOCKER_WAIT с. Дождитесь его запуска и повторите ./start.sh."
  return 1
}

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

# 2. Docker: если он установлен, но не работает, запускаем его сами
if ! docker info >/dev/null 2>&1; then
  start_docker || exit 1
fi

# 3. База
echo "==> PostgreSQL"
docker compose up -d || { echo "Не удалось поднять контейнер базы: docker compose up -d завершился с ошибкой."; exit 1; }
for _ in $(seq 1 30); do
  if docker compose exec -T db pg_isready -U sherpa -q; then break; fi
  sleep 1
done
docker compose exec -T db pg_isready -U sherpa -q || { echo "База не готова за 30 с"; exit 1; }

# 4. Фронтенд: сборка, если dist нет или исходники свежее сборки
if [ ! -f frontend/dist/index.html ] || [ -n "$(find frontend/src frontend/index.html frontend/vite.config.ts frontend/package.json -newer frontend/dist/index.html 2>/dev/null | head -1)" ]; then
  echo "==> Сборка фронтенда"
  command -v npm >/dev/null 2>&1 || { echo "Нужен Node.js 20.19+ / 22.12+ с npm: https://nodejs.org"; exit 1; }
  (cd frontend && { [ -d node_modules ] || npm install --no-fund --no-audit; } && npm run build)
fi

# 5. Сервер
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