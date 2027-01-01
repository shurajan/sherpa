#!/usr/bin/env bash
# Остановка Sherpa: веб-сервер, учебный сервис входа, локальная модель и контейнер PostgreSQL.
# ./stop.sh --keep-db — остановить только процессы, база останется запущенной.
set -euo pipefail
cd "$(dirname "$0")"

# Останавливает процесс из PID-файла, если это тот самый процесс: за время работы номер
# мог достаться чужой программе, и её останавливать нельзя.
#   $1 — PID-файл, $2 — чем должна быть запущена программа, $3 — как назвать её в сообщении
stop_process() {
  local file="$1" marker="$2" title="$3" pid
  if [ ! -f "$file" ]; then
    echo "$title: не запущен."
    return 0
  fi
  pid="$(cat "$file")"
  if [ -n "$pid" ] && ps -p "$pid" -o command= 2>/dev/null | grep -q -- "$marker"; then
    kill "$pid"
    for _ in $(seq 1 20); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.5
    done
    if kill -0 "$pid" 2>/dev/null; then
      kill -9 "$pid"
    fi
    echo "$title: остановлен (PID $pid)."
  else
    echo "$title: не запущен (PID-файл устарел)."
  fi
  rm -f "$file"
}

stop_process .web.pid sherpa.main "Веб-сервер"
if [ -f .oidc.pid ]; then
  stop_process .oidc.pid mock_oidc "Учебный сервис входа"
fi
# Локальные модели, которые поднял ./start.sh. Сервер модели, запущенный иначе, скрипт не трогает.
if [ -f .model.pid ]; then
  stop_process .model.pid llama-server "Сервер локальной модели"
fi
if [ -f .embed.pid ]; then
  stop_process .embed.pid llama-server "Сервер локальных эмбеддингов"
fi

if [ "${1:-}" = "--keep-db" ]; then
  echo "PostgreSQL оставлен запущенным."
else
  docker compose down
fi
