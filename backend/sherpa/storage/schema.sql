CREATE EXTENSION IF NOT EXISTS vector;

-- Проект: набор документов. Проектов несколько, поиск идёт по одному — выбранному.
-- Удаление проекта каскадом удаляет его документы и фрагменты.
CREATE TABLE IF NOT EXISTS projects (
  id          bigserial PRIMARY KEY,
  name        text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now(),
  embed_model text NOT NULL        -- какой моделью посчитаны эмбеддинги проекта
);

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

-- Журнал запросов
CREATE TABLE IF NOT EXISTS query_log (
  id          bigserial PRIMARY KEY,
  created_at  timestamptz NOT NULL DEFAULT now(),
  llm_model   text,
  project_name text,               -- название проекта на момент вопроса: журнал переживает удаление проекта
  question    text NOT NULL,
  tool_calls  jsonb,
  chunk_ids   bigint[],            -- фрагменты, которые видела модель; после удаления документа их уже нет
  answer      text,
  rating      text,                -- correct / incorrect
  comment     text
);

-- Базы, созданные до появления проектов: недостающие колонки.
-- Сами документы привязывает к проекту storage.connection.init_schema.
ALTER TABLE documents ADD COLUMN IF NOT EXISTS project_id bigint REFERENCES projects(id) ON DELETE CASCADE;
ALTER TABLE query_log ADD COLUMN IF NOT EXISTS project_name text;
