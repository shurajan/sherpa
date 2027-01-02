#!/usr/bin/env bash
# Запуск Sherpa: PostgreSQL в Docker + веб-интерфейс (http://127.0.0.1:8000).
# С mock = true в разделе [login] файла sherpa.toml вместе с ним поднимается учебный сервис входа
# (http://127.0.0.1:8001).
# Если Docker не запущен, скрипт запускает его сам и ждёт готовности.
#
# Локальная модель по умолчанию не запускается: она занимает память и нагружает машину.
#   ./start.sh --model       поднять llama-server (llama.cpp) под файл GGUF из папки models/:
#   ./start.sh --no-model    не поднимать, даже если в sherpa.toml стоит enabled = true в разделе [local_model]
# Нет файла или llama-server — скрипт сообщает об этом и запускает Sherpa без локальной модели.
# Какая модель отвечает, решает каталог models.toml: скрипт поднимает сервер и называет его адрес.
# Каталога нет — отвечает поднятая модель.
# Настройки локальной модели — раздел [local_model] в sherpa.toml: файл, имя, порт, размер контекста.
# Подробности и рекомендации — docs/local-model-tests.md.
#
# Настройки Sherpa лежат в трёх файлах: .env — только секреты, sherpa.toml — приложение,
# models.toml — подключаемые модели. Образцы: .env.example, sherpa.example.toml, models.example.toml.
#
# Повторный запуск не плодит процессы. Логи: .web.log, .oidc.log, .model.log, .embed.log; PID — в файлах *.pid.
# Остановка: ./stop.sh
set -euo pipefail
cd "$(dirname "$0")"

LOCAL_MODEL_FLAG=""
for arg in "$@"; do
  case "$arg" in
    --model) LOCAL_MODEL_FLAG=1 ;;
    --no-model) LOCAL_MODEL_FLAG=0 ;;
    *) echo "Неизвестный параметр: $arg. Допустимы: --model — запустить локальную модель, --no-model — не запускать."; exit 1 ;;
  esac
done

PID_FILE=".web.pid"
LOG_FILE=".web.log"
OIDC_PID_FILE=".oidc.pid"
OIDC_LOG_FILE=".oidc.log"
MODEL_PID_FILE=".model.pid"
MODEL_LOG_FILE=".model.log"
EMBED_PID_FILE=".embed.pid"
EMBED_LOG_FILE=".embed.log"

# Жив ли процесс из PID-файла и тот ли это процесс: номер мог достаться чужой программе
alive() {
  local pid
  pid="$(cat "$1" 2>/dev/null)" || return 1
  [ -n "$pid" ] && ps -p "$pid" -o command= 2>/dev/null | grep -q -- "$2"
}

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

# Настройки — те же, что видит сервер: переменная окружения, затем sherpa.toml и models.toml,
# затем значение по умолчанию (backend/sherpa/config.py). Ошибка в файле настроек останавливает запуск.
#   $1 — имя настройки
setting() {
  .venv/bin/python -m sherpa.config "$1"
}
PORT="$(setting WEB_PORT)"
OIDC_PORT="$(setting OIDC_MOCK_PORT)"
OIDC_MOCK="$(setting OIDC_MOCK)"
LOCAL_MODEL="${LOCAL_MODEL_FLAG:-$(setting LOCAL_MODEL)}"
LOCAL_PORT="$(setting LOCAL_MODEL_PORT)"
LOCAL_CONTEXT="$(setting LOCAL_MODEL_CONTEXT)"
LOCAL_EMBED_PORT="$(setting LOCAL_EMBED_PORT)"
# Файлы рядом с моделями, которые моделями для ответов не являются; первая строка — модели эмбеддингов
EMBED_NAMES='bge|embed|e5|nomic'
NOT_CHAT_NAMES="$EMBED_NAMES|mmproj|rerank"
# Сколько секунд ждать, пока модель загрузится в память
MODEL_WAIT=300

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

# 5. Учебный сервис входа: только когда он включён настройкой OIDC_MOCK
if [ "$OIDC_MOCK" = 1 ]; then
  if alive "$OIDC_PID_FILE" mock_oidc; then
    echo "==> Учебный сервис входа уже запущен (PID $(cat "$OIDC_PID_FILE"))"
  else
    echo "==> Учебный сервис входа (user1 … user5)"
    OIDC_MOCK_PORT="$OIDC_PORT" PYTHONPATH=backend nohup .venv/bin/python -m mock_oidc >"$OIDC_LOG_FILE" 2>&1 &
    echo $! >"$OIDC_PID_FILE"
  fi
  for _ in $(seq 1 15); do
    curl -sf "http://127.0.0.1:$OIDC_PORT/.well-known/openid-configuration" >/dev/null 2>&1 && break
    if ! alive "$OIDC_PID_FILE" mock_oidc; then
      echo "Учебный сервис входа упал при запуске, последние строки лога:"
      tail -5 "$OIDC_LOG_FILE"
      exit 1
    fi
    sleep 1
  done
fi

# 6. Локальная модель — только по просьбе: llama-server под файл GGUF из models/.
#    Не получилось — приложение запускается без неё.

# Первый файл GGUF в models/ (и вложенных папках), имя которого подходит ($1 — yes) или не подходит ($1 — no) под $2
find_gguf() {
  [ -d models ] || return 0
  if [ "$1" = yes ]; then
    find models -name '*.gguf' 2>/dev/null | sort | grep -iE "/[^/]*($2)[^/]*$" | head -1 || true
  else
    find models -name '*.gguf' 2>/dev/null | sort | grep -viE "/[^/]*($2)[^/]*$" | head -1 || true
  fi
}

# Поднимает llama-server и ждёт, пока модель загрузится. Возвращает 1, если сервер не поднялся.
#   $1 — PID-файл, $2 — лог, $3 — порт, $4 — как назвать в сообщениях, остальное — параметры llama-server
start_llama() {
  local pid_file="$1" log_file="$2" port="$3" title="$4"
  shift 4
  if alive "$pid_file" llama-server; then
    echo "==> $title уже запущена (PID $(cat "$pid_file"))"
    return 0
  fi
  MODEL_STARTED=1
  echo "==> $title: загружаю в память"
  nohup llama-server --host 127.0.0.1 --port "$port" "$@" >"$log_file" 2>&1 &
  echo $! >"$pid_file"
  for _ in $(seq 1 "$MODEL_WAIT"); do
    # Пока модель грузится, /health отвечает 503
    curl -sf "http://127.0.0.1:$port/health" >/dev/null 2>&1 && return 0
    if ! alive "$pid_file" llama-server; then
      echo "$title не запустилась, последние строки $log_file:"
      tail -5 "$log_file"
      rm -f "$pid_file"
      return 1
    fi
    sleep 1
  done
  echo "$title не загрузилась за $MODEL_WAIT с — смотрите $log_file"
  return 1
}

MODEL_STARTED=0
if [ "$LOCAL_MODEL" = 1 ]; then
  CHAT_GGUF="$(setting LOCAL_MODEL_GGUF)"
  [ -n "$CHAT_GGUF" ] || CHAT_GGUF="$(find_gguf no "$NOT_CHAT_NAMES")"
  if [ -z "$CHAT_GGUF" ]; then
    echo "==> Локальная модель: в models/ нет файла GGUF — отвечает модель из настроек"
  elif [ ! -f "$CHAT_GGUF" ]; then
    echo "==> Локальная модель: нет файла $CHAT_GGUF — отвечает модель из настроек"
  elif ! command -v llama-server >/dev/null 2>&1; then
    echo "==> Локальная модель: не найден llama-server (brew install llama.cpp) — отвечает модель из настроек"
  else
    CHAT_NAME="$(setting LOCAL_MODEL_NAME)"
    [ -n "$CHAT_NAME" ] || CHAT_NAME="$(basename "$CHAT_GGUF" .gguf)"
    # Адрес эмбеддингов запоминаем до подмены LLM_*: без своего адреса они идут туда же, куда LLM
    EMBED_URL="$(setting EMBED_BASE_URL)"
    EMBED_KEY="$(setting EMBED_API_KEY)"
    if start_llama "$MODEL_PID_FILE" "$MODEL_LOG_FILE" "$LOCAL_PORT" "Локальная модель $CHAT_NAME" \
        --model "$CHAT_GGUF" --alias "$CHAT_NAME" --jinja --ctx-size "$LOCAL_CONTEXT"; then
      if [ -f "$(setting MODELS_FILE)" ]; then
        echo "    Адрес: http://127.0.0.1:$LOCAL_PORT/v1, имя модели: $CHAT_NAME. Какая модель отвечает, решает models.toml."
      else
        export LLM_BASE_URL="http://127.0.0.1:$LOCAL_PORT/v1" LLM_API_KEY="local" LLM_MODEL="$CHAT_NAME"
        export EMBED_BASE_URL="$EMBED_URL" EMBED_API_KEY="$EMBED_KEY"
        echo "    Каталога models.toml нет: на вопросы отвечает она. Погасить её: ./stop.sh"
      fi
    else
      echo "    Отвечает модель из настроек."
    fi
    # Локальные эмбеддинги — только когда на них указывает адрес эмбеддингов: смена модели эмбеддингов
    # делает прежние пространства непригодными, поэтому сама она не подменяется
    case "$EMBED_URL" in
      "http://localhost:$LOCAL_EMBED_PORT/v1"|"http://127.0.0.1:$LOCAL_EMBED_PORT/v1")
        EMBED_GGUF="$(setting LOCAL_EMBED_GGUF)"
        [ -n "$EMBED_GGUF" ] || EMBED_GGUF="$(find_gguf yes "$EMBED_NAMES")"
        if [ -n "$EMBED_GGUF" ] && [ -f "$EMBED_GGUF" ]; then
          start_llama "$EMBED_PID_FILE" "$EMBED_LOG_FILE" "$LOCAL_EMBED_PORT" "Локальная модель эмбеддингов" \
            --model "$EMBED_GGUF" --alias "$(setting EMBED_MODEL)" --embedding \
            --ctx-size 8192 --batch-size 8192 --ubatch-size 8192 \
            || echo "    Загрузка документов и поиск по смыслу работать не будут, пока она не запущена."
        else
          echo "==> Адрес эмбеддингов указывает на локальный сервер, но в models/ нет файла модели эмбеддингов (bge-m3)"
        fi
        ;;
    esac
  fi
fi

# 7. Сервер
if alive "$PID_FILE" sherpa.main; then
  echo "Уже запущен (PID $(cat "$PID_FILE")): http://127.0.0.1:$PORT"
  if [ "$MODEL_STARTED" = 1 ]; then
    echo "Веб-сервер запущен раньше локальной модели и о ней не знает. Перезапустите: ./stop.sh && ./start.sh"
  fi
  exit 0
fi
echo "==> Веб-сервер"
nohup .venv/bin/python -m sherpa.main >"$LOG_FILE" 2>&1 &
echo $! >"$PID_FILE"

for _ in $(seq 1 30); do
  # /api/auth/info — адрес, который отвечает без входа
  if curl -sf "http://127.0.0.1:$PORT/api/auth/info" >/dev/null 2>&1; then
    echo "Готово: http://127.0.0.1:$PORT  (лог: $LOG_FILE). Пространства создаются в самом интерфейсе."
    if [ "$OIDC_MOCK" = 1 ]; then
      echo "Вход — через учебный сервис: пользователи от user1 до user5, без пароля. Только для разработки."
    fi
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