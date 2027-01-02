CREATE EXTENSION IF NOT EXISTS vector;

-- Пользователь. Появляется при первом входе: кто он, говорит сервис входа (OpenID Connect).
-- Паролей Sherpa не хранит.
CREATE TABLE IF NOT EXISTS users (
  id            bigserial PRIMARY KEY,
  issuer        text NOT NULL,     -- адрес сервиса входа, который назвал пользователя
  subject       text NOT NULL,     -- постоянный номер пользователя у этого сервиса (sub)
  name          text NOT NULL,     -- имя для показа; обновляется при каждом входе
  email         text,              -- по нему пользователя приглашают в пространство до первого входа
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

-- Пространство: набор документов. Пространств несколько, поиск идёт по одному — выбранному.
-- Удаление пространства каскадом удаляет его документы и фрагменты.
-- Кто видит пространство, решает audience; кто им распоряжается — записи space_people с ролью owner.
CREATE TABLE IF NOT EXISTS spaces (
  id          bigserial PRIMARY KEY,
  created_by  bigint REFERENCES users(id) ON DELETE SET NULL,   -- кто создал; прав не даёт
  name        text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  embed_model text NOT NULL,       -- какой моделью посчитаны эмбеддинги пространства
  llm_model   text,                -- модель пространства: идентификатор из каталога моделей; пусто — по умолчанию
  note        text,                -- справка о пространстве: кто команда и что ей важно; не источник ответа
  note_by     bigint REFERENCES users(id) ON DELETE SET NULL,   -- кто и когда менял справку
  note_at     timestamptz,
  glossary_by bigint REFERENCES users(id) ON DELETE SET NULL,   -- кто и когда менял словарь
  glossary_at timestamptz,
  -- Кому пространство открыто: private — только владельцам, listed — ещё и названным людям, all — всем, кто вошёл
  audience    text NOT NULL DEFAULT 'private' CHECK (audience IN ('private', 'listed', 'all')),
  -- Описание для каталога: его читают на карточке пространства, и по нему пространство находят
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

CREATE INDEX IF NOT EXISTS spaces_about_idx ON spaces USING gin (about_tsv);

-- Люди пространства. Владелец (owner) может всё, владельцев несколько. Пользователь (user) спрашивает
-- и оценивает ответы; запись нужна, когда пространство открыто названным людям.
-- Строка без user_id — приглашение по адресу почты: при первом входе с этим адресом она привязывается к человеку.
CREATE TABLE IF NOT EXISTS space_people (
  id          bigserial PRIMARY KEY,
  space_id  bigint NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
  user_id     bigint REFERENCES users(id) ON DELETE CASCADE,
  email       text,                -- адрес приглашения, строчными; у вошедшего человека не нужен
  role        text NOT NULL CHECK (role IN ('owner', 'user')),
  added_by    bigint REFERENCES users(id) ON DELETE SET NULL,
  added_at    timestamptz NOT NULL DEFAULT now(),
  CHECK (user_id IS NOT NULL OR email IS NOT NULL),
  UNIQUE (space_id, user_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS space_people_invite_idx ON space_people (space_id, email) WHERE user_id IS NULL;
CREATE INDEX IF NOT EXISTS space_people_user_idx ON space_people (user_id);

-- Словарь команды: термины, которыми пользуются аналитики, и их определения.
-- Помогает модели понять вопрос и подобрать слова для поиска; источником ответа не служит.
CREATE TABLE IF NOT EXISTS glossary (
  id          bigserial PRIMARY KEY,
  space_id  bigint NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
  term        text NOT NULL,
  synonyms    text[] NOT NULL DEFAULT '{}',   -- сокращения и разговорные названия
  definition  text NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS glossary_space_idx ON glossary (space_id);

-- Реестр документов пространства
CREATE TABLE IF NOT EXISTS documents (
  id           text PRIMARY KEY,   -- уникален во всей базе: p<пространство>-<имя файла>
  space_id   bigint REFERENCES spaces(id) ON DELETE CASCADE,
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

CREATE INDEX IF NOT EXISTS documents_space_idx ON documents (space_id);
-- Служебный документ с записями «вопрос — ответ» (тип space_answer) у пространства один
CREATE UNIQUE INDEX IF NOT EXISTS documents_answers_idx ON documents (space_id) WHERE doc_type = 'space_answer';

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

-- Записи «вопрос — ответ»: знания пространства, которые пишут его владельцы. Сама запись — фрагмент
-- служебного документа пространства (тип space_answer): вопрос лежит в path, ответ — в text, поэтому поиск
-- и проверка ссылок находят запись так же, как пункт документа. Здесь — то, чего у фрагмента нет.
-- Правка записи заменяет фрагмент новым: номер фрагмента всегда значит один и тот же текст.
CREATE TABLE IF NOT EXISTS answers (
  id          bigserial PRIMARY KEY,
  space_id  bigint NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
  chunk_id    bigint NOT NULL UNIQUE REFERENCES chunks(id) ON DELETE CASCADE,
  kind        text NOT NULL DEFAULT 'clarification',   -- clarification: разъяснение владельца
  lang        text NOT NULL DEFAULT 'ru',              -- язык записи, как у документа: ru / en
  created_by  bigint REFERENCES users(id) ON DELETE SET NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_by  bigint REFERENCES users(id) ON DELETE SET NULL,
  updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS answers_space_idx ON answers (space_id, id);

-- Диалог: вопросы и ответы по одному пространству, к которым можно вернуться.
-- Сами вопросы и ответы лежат в журнале (query_log) и ссылаются на диалог.
CREATE TABLE IF NOT EXISTS conversations (
  id          bigserial PRIMARY KEY,
  space_id  bigint NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
  -- Автор диалога. Диалог личный: его видит только автор, даже когда пространство станет общим.
  user_id     bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title       text NOT NULL,       -- по первому вопросу; пользователь может переименовать
  created_at  timestamptz NOT NULL DEFAULT now(),
  updated_at  timestamptz NOT NULL DEFAULT now()   -- время последнего ответа: по нему сортируется список
);

CREATE INDEX IF NOT EXISTS conversations_space_idx ON conversations (space_id, user_id, updated_at DESC);

-- Журнал запросов. Запись журнала — она же ход диалога.
CREATE TABLE IF NOT EXISTS query_log (
  id          bigserial PRIMARY KEY,
  created_at  timestamptz NOT NULL DEFAULT now(),
  llm_model   text,
  user_id     bigint REFERENCES users(id) ON DELETE SET NULL,   -- кто спросил
  space_name text,               -- название пространства на момент вопроса: журнал переживает удаление пространства
  -- Само пространство: по нему считается популярность. После удаления пространства — пусто.
  space_id  bigint REFERENCES spaces(id) ON DELETE SET NULL,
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
  context     jsonb
);

CREATE INDEX IF NOT EXISTS query_log_conversation_idx ON query_log (conversation_id, id);
CREATE INDEX IF NOT EXISTS query_log_space_idx ON query_log (space_id, created_at);

-- Вопрос владельцам пространства — отдельное сообщение со своим текстом: к сообщениям чата он не привязан.
-- Владельцы видят вопрос, контекст и имя спросившего; сам диалог остаётся личным.
CREATE TABLE IF NOT EXISTS owner_questions (
  id          bigserial PRIMARY KEY,
  space_id    bigint NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
  user_id     bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,   -- кто спросил
  question    text NOT NULL,
  -- Краткое содержание диалога, из которого задан вопрос: его составила модель, а человек мог поправить
  -- или стереть. В знания пространства не попадает.
  context     text,
  created_at  timestamptz NOT NULL DEFAULT now(),
  -- Вопрос закрыт владельцем: в списке «Открытые вопросы» его больше нет.
  -- resolution — чем закрыт: answered (владелец ответил: ответ стал записью знаний, см. answer_id)
  -- или dismissed (закрыт без ответа)
  resolved_at timestamptz,
  resolved_by bigint REFERENCES users(id) ON DELETE SET NULL,
  resolution  text,
  -- Запись знаний, которой владелец ответил. Запись удалили — ссылка обнуляется, вопрос остаётся закрытым.
  answer_id   bigint REFERENCES answers(id) ON DELETE SET NULL,
  -- Когда спросивший увидел, что вопрос закрыт. Пусто — на вопросе в его списке стоит отметка.
  seen_at     timestamptz
);

CREATE INDEX IF NOT EXISTS owner_questions_space_idx ON owner_questions (space_id, resolved_at, id);
CREATE INDEX IF NOT EXISTS owner_questions_user_idx ON owner_questions (user_id, space_id, id);

-- Личный контекст: что человек сообщил о себе и о своих вопросах в одном пространстве. Модель получает
-- его с каждым вопросом этого человека. Видит его только он сам.
CREATE TABLE IF NOT EXISTS personal_contexts (
  space_id   bigint NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
  user_id    bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  text       text NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (space_id, user_id)
);

-- Личный контекст по умолчанию: заготовка, которую человек держит в своих настройках. Модель его не получает:
-- он только предлагается, когда человек пишет личный контекст в пространстве, где его ещё нет.
CREATE TABLE IF NOT EXISTS personal_defaults (
  user_id    bigint PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  text       text NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now()
);
