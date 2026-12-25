#!/usr/bin/env bash
# Остановка Sherpa: веб-сервер и контейнер PostgreSQL.
# ./stop.sh --keep-db — остановить только веб-сервер, база останется запущенной.
set -euo pipefail
cd "$(dirname "$0")"

PID_FILE=".web.pid"

if [ -f "$PID_FILE" ]; then
  pid="$(cat "$PID_FILE")"
  if kill -0 "$pid" 2>/dev/null; then
    kill "$pid"
    for _ in $(seq 1 20); do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.5
    done
    if kill -0 "$pid" 2>/dev/null; then
      kill -9 "$pid"
    fi
    echo "Веб-сервер остановлен (PID $pid)."
  else
    echo "Веб-сервер не запущен (PID-файл устарел)."
  fi
  rm -f "$PID_FILE"
else
  echo "Веб-сервер не запущен."
fi

if [ "${1:-}" = "--keep-db" ]; then
  echo "PostgreSQL оставлен запущенным."
else
  docker compose down
fi