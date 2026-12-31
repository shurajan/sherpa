CREATE EXTENSION IF NOT EXISTS vector;

-- Пользователь. Появляется при первом входе: кто он, говорит сервис входа (OpenID Connect).
-- Паролей Sherpa не хранит.
CREATE TABLE IF NOT EXISTS users (
  id            bigserial PRIMARY KEY,
  issuer        text NOT NULL,     -- адрес сервиса входа, который назвал пользователя
  subject       text NOT NULL,     -- постоянный номер пользователя у этого сервиса (sub)
  name          text NOT NULL,     -- имя для показа; обновляется при каждом входе
  email         text,              -- по нему пользователя добавят в чужой проект
  created_at    timestamptz NOT NULL DEFAULT now(),
  last_login_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (issuer, subject)
);

-- Сессия: вход пользователя в одном браузере. Выход удаляет запись.
CREATE TABLE IF NOT EXISTS sessions (
  token_hash  text PRIMARY KEY,    -- хеш токена из cookie: по копии базы сессию не продолжить
  user_id     bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS sessions_user_idx ON sessions (user_id);

-- Начатый вход: то, что нужно помнить между уходом на сервис входа и возвратом с кодом
CREATE TABLE IF NOT EXISTS logins (
  state       text PRIMARY KEY,    -- возвращается сервисом входа и лежит в cookie браузера, начавшего вход
  nonce       text NOT NULL,       -- должен вернуться в токене: токен выдан именно на этот вход
  verifier    text NOT NULL,       -- PKCE: предъявляется при обмене кода
  expires_at  timestamptz NOT NULL
);

-- Проект: набор документов. Проектов несколько, поиск идёт по одному — выбранному.
-- Удаление проекта каскадом удаляет его документы и фрагменты.
-- Проект видит и меняет только владелец.
CREATE TABLE IF NOT EXISTS projects (
  id          bigserial PRIMARY KEY,
  owner_id    bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name        text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  embed_model text NOT NULL,       -- какой моделью посчитаны эмбеддинги проекта
  note        text                 -- справка о проекте: кто команда и что ей важно; не источник ответа
);

-- Словарь команды: термины, которыми пользуются аналитики, и их определения.
-- Помогает модели понять вопрос и подобрать слова для поиска; источником ответа не служит.
CREATE INDEX IF NOT EXISTS projects_owner_idx ON projects (owner_id);

CREATE TABLE IF NOT EXISTS glossary (
  id          bigserial PRIMARY KEY,
  project_id  bigint NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  term        text NOT NULL,
  synonyms    text[] NOT NULL DEFAULT '{}',   -- сокращения и разговорные названия
  definition  text NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS glossary_project_idx ON glossary (project_id);

-- Реестр документов проекта
CREATE TABLE IF NOT EXISTS documents (
  id           text PRIMARY KEY,   -- уникален во всей базе: p<проект>-<имя файла>
  project_id   bigint REFERENCES projects(id) ON DELETE CASCADE,
  title        text NOT NULL,
  doc_type     text NOT NULL,      -- law / regulator_act / internal_policy / unknown
  issuer       text,
  number       text,
  edition_date date,
  source_file  text
);

-- Фрагменты: один пункт или статья = одна строка
CREATE TABLE IF NOT EXISTS chunks (
  id        bigserial PRIMARY KEY,
  doc_id    text NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  seq       int  NOT NULL,         -- порядок фрагмента в документе
  section   text NOT NULL,         -- путь до раздела/статьи, нужен для open_section
  path      text NOT NULL,         -- полный путь до пункта: "Раздел 3 > п. 3.2"
  text      text NOT NULL,
  doc_type  text NOT NULL,         -- дублируется из documents для фильтра без join
  tsv       tsvector GENERATED ALWAYS AS (to_tsvector('russian', path || ' ' || text)) STORED,
  -- Размерность не задана: векторного индекса в MVP нет (точный перебор),
  -- поэтому модель эмбеддингов можно менять без изменения схемы.
  embedding vector
);

CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_doc_idx ON chunks (doc_id, seq);

-- Диалог: вопросы и ответы по одному проекту, к которым можно вернуться.
-- Сами вопросы и ответы лежат в журнале (query_log) и ссылаются на диалог.
CREATE TABLE IF NOT EXISTS conversations (
  id          bigserial PRIMARY KEY,
  project_id  bigint NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  -- Автор диалога. Диалог личный: его видит только автор, даже когда проект станет общим.
  user_id     bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title       text NOT NULL,       -- по первому вопросу; пользователь может переименовать
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now()   -- время последнего ответа: по нему сортируется список
);

CREATE INDEX IF NOT EXISTS conversations_project_idx ON conversations (project_id, user_id, updated_at DESC);

-- Журнал запросов. Запись журнала — она же ход диалога.
CREATE TABLE IF NOT EXISTS query_log (
  id          bigserial PRIMARY KEY,
  created_at  timestamptz NOT NULL DEFAULT now(),
  llm_model   text,
  user_id     bigint REFERENCES users(id) ON DELETE SET NULL,   -- кто спросил
  project_name text,               -- название проекта на момент вопроса: журнал переживает удаление проекта
  -- Диалог, в котором задан вопрос. Журнал переживает и удаление диалога: ссылка обнуляется.
  conversation_id bigint REFERENCES conversations(id) ON DELETE SET NULL,
  question    text NOT NULL,
  tool_calls  jsonb,
  chunk_ids   bigint[],            -- фрагменты, которые видела модель; после удаления документа их уже нет
  answer      text,
  -- Источники ответа с текстом на момент ответа: сохранённый диалог читается и после замены документа
  sources     jsonb,
  unknown_citations bigint[],      -- ссылки ответа, которые не прошли проверку
  -- Что из контекста команды получила модель с этим вопросом: справка и термины словаря
  context     jsonb,
  rating      text,                -- correct / incorrect
  comment     text
);

CREATE INDEX IF NOT EXISTS query_log_conversation_idx ON query_log (conversation_id, id);
