CREATE EXTENSION IF NOT EXISTS vector;

-- Пользователь. Появляется при первом входе: кто он, говорит сервис входа (OpenID Connect).
-- Паролей Sherpa не хранит.
CREATE TABLE IF NOT EXISTS users (
  id            bigserial PRIMARY KEY,
  issuer        text NOT NULL,     -- адрес сервиса входа, который назвал пользователя
  subject       text NOT NULL,     -- постоянный номер пользователя у этого сервиса (sub)
  name          text NOT NULL,     -- имя для показа; обновляется при каждом входе
  email         text,              -- по нему пользователя приглашают в проект до первого входа
  created_at    timestamptz NOT NULL DEFAULT now(),
  last_login_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (issuer, subject)
);

CREATE INDEX IF NOT EXISTS users_email_idx ON users (lower(email));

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
-- Кто видит проект, решает audience; кто им распоряжается — записи project_people с ролью owner.
CREATE TABLE IF NOT EXISTS projects (
  id          bigserial PRIMARY KEY,
  created_by  bigint REFERENCES users(id) ON DELETE SET NULL,   -- кто создал; прав не даёт
  name        text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  embed_model text NOT NULL,       -- какой моделью посчитаны эмбеддинги проекта
  llm_model   text,                -- модель проекта: идентификатор из каталога моделей; пусто — по умолчанию
  note        text,                -- справка о проекте: кто команда и что ей важно; не источник ответа
  note_by     bigint REFERENCES users(id) ON DELETE SET NULL,   -- кто и когда менял справку
  note_at     timestamptz,
  glossary_by bigint REFERENCES users(id) ON DELETE SET NULL,   -- кто и когда менял словарь
  glossary_at timestamptz,
  -- Кому проект открыт: private — только владельцам, listed — ещё и названным людям, all — всем, кто вошёл
  audience    text NOT NULL DEFAULT 'private' CHECK (audience IN ('private', 'listed', 'all')),
  -- Описание для каталога: его читают на карточке проекта, и по нему проект находят
  description text NOT NULL DEFAULT '',
  examples    text NOT NULL DEFAULT '',                         -- примеры вопросов, по одному в строке
  about_by    bigint REFERENCES users(id) ON DELETE SET NULL,   -- кто и когда менял описание
  about_at    timestamptz,
  about_embedding   vector,        -- вектор названия, описания и примеров
  about_embed_model text,          -- какой моделью он посчитан: с вектором другой модели запрос не сравнить
  about_tsv   tsvector GENERATED ALWAYS AS
              (to_tsvector('russian', name || ' ' || description || ' ' || examples)) STORED,
  docs_changed_at timestamptz      -- когда последний раз добавляли или удаляли документ
);

CREATE INDEX IF NOT EXISTS projects_about_idx ON projects USING gin (about_tsv);
ALTER TABLE projects ADD COLUMN IF NOT EXISTS llm_model text;

-- Люди проекта. Владелец (owner) может всё, владельцев несколько. Пользователь (user) спрашивает
-- и оценивает ответы; запись нужна, когда проект открыт названным людям.
-- Строка без user_id — приглашение по адресу почты: при первом входе с этим адресом она привязывается к человеку.
CREATE TABLE IF NOT EXISTS project_people (
  id          bigserial PRIMARY KEY,
  project_id  bigint NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  user_id     bigint REFERENCES users(id) ON DELETE CASCADE,
  email       text,                -- адрес приглашения, строчными; у вошедшего человека не нужен
  role        text NOT NULL CHECK (role IN ('owner', 'user')),
  added_by    bigint REFERENCES users(id) ON DELETE SET NULL,
  added_at    timestamptz NOT NULL DEFAULT now(),
  CHECK (user_id IS NOT NULL OR email IS NOT NULL),
  UNIQUE (project_id, user_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS project_people_invite_idx ON project_people (project_id, email) WHERE user_id IS NULL;
CREATE INDEX IF NOT EXISTS project_people_user_idx ON project_people (user_id);

-- Словарь команды: термины, которыми пользуются аналитики, и их определения.
-- Помогает модели понять вопрос и подобрать слова для поиска; источником ответа не служит.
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
  source_file  text,
  -- Язык документа: ru / en. От него зависят правила нарезки и язык, на котором модель ищет.
  -- Поиск по словам от него не зависит: конфигурация russian приводит к основе и английские слова.
  lang         text NOT NULL DEFAULT 'ru',
  added_by     bigint REFERENCES users(id) ON DELETE SET NULL,   -- кто и когда загрузил
  added_at     timestamptz NOT NULL DEFAULT now()
);

-- База, созданная до появления колонки, получает её при запуске: прежние документы считаются русскими
ALTER TABLE documents ADD COLUMN IF NOT EXISTS lang text NOT NULL DEFAULT 'ru';

CREATE INDEX IF NOT EXISTS documents_project_idx ON documents (project_id);
-- Служебный документ с записями «вопрос — ответ» (тип project_answer) у проекта один
CREATE UNIQUE INDEX IF NOT EXISTS documents_answers_idx ON documents (project_id) WHERE doc_type = 'project_answer';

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

-- Записи «вопрос — ответ»: знания проекта, которые пишут его владельцы. Сама запись — фрагмент
-- служебного документа проекта (тип project_answer): вопрос лежит в path, ответ — в text, поэтому поиск
-- и проверка ссылок находят запись так же, как пункт документа. Здесь — то, чего у фрагмента нет.
-- Правка записи заменяет фрагмент новым: номер фрагмента всегда значит один и тот же текст.
CREATE TABLE IF NOT EXISTS answers (
  id          bigserial PRIMARY KEY,
  project_id  bigint NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
  chunk_id    bigint NOT NULL UNIQUE REFERENCES chunks(id) ON DELETE CASCADE,
  kind        text NOT NULL DEFAULT 'clarification',   -- clarification: разъяснение владельца
  lang        text NOT NULL DEFAULT 'ru',              -- язык записи, как у документа: ru / en
  created_by  bigint REFERENCES users(id) ON DELETE SET NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_by  bigint REFERENCES users(id) ON DELETE SET NULL,
  updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS answers_project_idx ON answers (project_id, id);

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
  -- Сам проект: по нему считается популярность и собираются вопросы без ответа. После удаления проекта — пусто.
  project_id  bigint REFERENCES projects(id) ON DELETE SET NULL,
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
  -- Человек нажал под ответом «Уточнить у владельца»: с этого времени вопрос ждёт владельцев проекта.
  -- comment — что он им написал: чего не хватило в ответе или что в нём не так. Может быть пустым.
  asked_at    timestamptz,
  comment     text,
  -- Вопрос закрыт владельцем проекта: в списке «Вопросы без ответа» его больше нет.
  -- resolution — чем закрыт: handled (разобрано), dismissed (оставлен без ответа)
  -- или answered (владелец ответил: ответ стал записью знаний, см. answer_id)
  resolved_at timestamptz,
  resolved_by bigint REFERENCES users(id) ON DELETE SET NULL,
  resolution  text
);

-- База, созданная до появления колонки, получает её при запуске: журнал и проекты остаются
ALTER TABLE query_log ADD COLUMN IF NOT EXISTS resolution text;
ALTER TABLE query_log ADD COLUMN IF NOT EXISTS asked_at timestamptz;
-- Запись знаний, которой владелец ответил на этот вопрос. Запись удалили — ссылка обнуляется,
-- вопрос остаётся закрытым.
ALTER TABLE query_log ADD COLUMN IF NOT EXISTS answer_id bigint REFERENCES answers(id) ON DELETE SET NULL;
-- Когда спросивший открыл диалог с этим разъяснением. Пусто — на диалоге стоит отметка.
ALTER TABLE query_log ADD COLUMN IF NOT EXISTS answer_seen_at timestamptz;

CREATE INDEX IF NOT EXISTS query_log_conversation_idx ON query_log (conversation_id, id);
CREATE INDEX IF NOT EXISTS query_log_project_idx ON query_log (project_id, created_at);
CREATE INDEX IF NOT EXISTS query_log_answer_idx ON query_log (answer_id) WHERE answer_id IS NOT NULL;
