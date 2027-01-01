#!/usr/bin/env bash
# Живые тесты: Sherpa целиком на локальной модели — загрузка документов примера, вопросы, проверка ответов.
# В обычный прогон тестов не входят и запускаются только этой командой — изредка: модель заметно нагружает машину.
#
#   ./live-test.sh                 вопросы к маленькому учебному примеру corpus-en — пара минут
#   ./live-test.sh corpus-esma     вопросы к настоящим документам ESMA — около восьми минут
#   ./live-test.sh all             все наборы из examples/questions
#
# Что нужно:
#   1. llama-server из llama.cpp:            brew install llama.cpp
#   2. Файлы GGUF в папке models/ в корне:   модель эмбеддингов bge-m3 и одна или несколько моделей для ответов.
#      Каждая модель для ответов проходит вопросы по очереди — так модели сравниваются одним прогоном.
#   3. Docker: скрипт поднимает базу и создаёт в ней отдельную тестовую базу sherpa_test.
#
# Вместо файлов можно указать работающий сервер (Ollama, LM Studio):
#   SHERPA_LIVE_LLM_URL=http://localhost:1234/v1 SHERPA_LIVE_LLM_MODEL=имя ./live-test.sh
# Все настройки — в backend/tests/live/settings.py. Подробности — docs/local-model-tests.md.
#
# Серверы моделей скрипт поднимает сам и гасит после прогона; их журналы и отчёт — в папке .live/.
set -euo pipefail
cd "$(dirname "$0")"

# Наборы вопросов: параметры скрипта важнее переменной окружения; без них — набор по умолчанию
if [ "$#" -gt 0 ]; then
  SHERPA_LIVE_SETS="$(IFS=,; echo "$*")"
  export SHERPA_LIVE_SETS
fi

TEST_DB="sherpa_test"
PYTHON=".venv/bin/python"
[ -x "$PYTHON" ] || { echo "Нет $PYTHON: создайте окружение, как описано в README.md"; exit 1; }
docker info >/dev/null 2>&1 || { echo "Docker не запущен: запустите его или выполните ./start.sh"; exit 1; }

echo "==> База данных"
docker compose up -d db >/dev/null
for _ in $(seq 1 30); do
  docker compose exec -T db pg_isready -U sherpa >/dev/null 2>&1 && break
  sleep 1
done
exists="$(docker compose exec -T db psql -U sherpa -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname = '$TEST_DB'")"
[ "$exists" = "1" ] || docker compose exec -T db psql -U sherpa -d postgres -c "CREATE DATABASE $TEST_DB" >/dev/null

echo "==> Живые тесты (модели грузятся в память: первый ответ — через минуту-другую)"
cd backend
SHERPA_LIVE=1 SHERPA_TEST_DATABASE_URL="postgresql://sherpa:sherpa@localhost:5433/$TEST_DB" \
  "../$PYTHON" -m unittest -v tests.live.test_live
