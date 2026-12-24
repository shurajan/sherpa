CREATE EXTENSION IF NOT EXISTS vector;

-- Реестр документов
CREATE TABLE IF NOT EXISTS documents (
  id           text PRIMARY KEY,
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

-- Служебные настройки: какой моделью посчитаны эмбеддинги
CREATE TABLE IF NOT EXISTS settings (
  key   text PRIMARY KEY,
  value text NOT NULL
);

-- Журнал запросов
CREATE TABLE IF NOT EXISTS query_log (
  id          bigserial PRIMARY KEY,
  created_at  timestamptz NOT NULL DEFAULT now(),
  llm_model   text,
  question    text NOT NULL,
  tool_calls  jsonb,
  chunk_ids   bigint[],
  answer      text,
  rating      text,                -- correct / incorrect
  comment     text
);
