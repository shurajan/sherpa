import { useEffect, useRef } from "react";
import { useT } from "../../i18n";
import Icon from "../../shared/Icon";
import Markdown from "../../shared/markdown/Markdown";
import { isAnswer, sourceMeta, sourceTitle, type Source } from "../../shared/source";

/**
 * Источник ответа: фрагмент документа, на который сослалась модель, с реквизитами документа.
 * Запись «вопрос — ответ» показана иначе: вид и дата вместо реквизитов, вопрос вместо пути —
 * человек видит, что это не текст документа.
 * Открывается по ссылке в тексте; стрелки листают источники того же ответа, Escape закрывает.
 */
export default function SourcePanel({
  sources,
  selected,
  onSelect,
  onClose,
}: {
  /** Источники ответа в том порядке, в каком они пронумерованы в тексте. */
  sources: Source[];
  /** Открытый источник: номер фрагмента в базе. */
  selected: number;
  onSelect: (id: number) => void;
  onClose: () => void;
}) {
  const t = useT();
  const panel = useRef<HTMLElement>(null);
  const body = useRef<HTMLDivElement>(null);
  const index = Math.max(
    0,
    sources.findIndex((s) => s.id === selected),
  );
  const source = sources[index];

  // Фокус переходит в панель, чтобы её можно было листать и закрыть с клавиатуры
  const cameFrom = useRef<Element | null>(null);
  useEffect(() => {
    cameFrom.current = document.activeElement;
    panel.current?.focus();
  }, []);
  useEffect(() => {
    // В фигурных скобках: в новых браузерах scrollTo возвращает Promise, а эффект принял бы его за функцию очистки
    body.current?.scrollTo(0, 0);
  }, [selected]);

  /** Закрытие из самой панели возвращает фокус на ссылку, с которой её открыли. */
  function close() {
    onClose();
    if (cameFrom.current instanceof HTMLElement) cameFrom.current.focus();
  }

  if (!source) return null;
  const go = (step: number) => {
    const next = sources[index + step];
    if (next) onSelect(next.id);
  };

  return (
    <aside
      ref={panel}
      className="source-panel"
      aria-label={t("source.panel")}
      tabIndex={-1}
      onKeyDown={(e) => {
        if (e.key === "Escape") close();
        if (e.key === "ArrowLeft") go(-1);
        if (e.key === "ArrowRight") go(1);
      }}
    >
      <div className="source-panel-head">
        <span className="source-panel-count" aria-live="polite">
          {t("source.count", { index: index + 1, total: sources.length })}
        </span>
        <button
          className="icon-btn"
          title={t("source.prev")}
          aria-label={t("source.prev")}
          disabled={index === 0}
          onClick={() => go(-1)}
        >
          <Icon name="prev" />
        </button>
        <button
          className="icon-btn"
          title={t("source.next")}
          aria-label={t("source.next")}
          disabled={index === sources.length - 1}
          onClick={() => go(1)}
        >
          <Icon name="next" />
        </button>
        <button className="icon-btn" title={t("action.close")} aria-label={t("source.close")} onClick={close}>
          <Icon name="close" />
        </button>
      </div>
      <div className="source-panel-body" ref={body}>
        <h2 className="source-title">{sourceTitle(source)}</h2>
        <div className="source-meta">{sourceMeta(source)}</div>
        <div className="source-path">{source.path}</div>
        {source.stale && (
          <div className="source-stale-note">{t(isAnswer(source) ? "source.answer.stale" : "source.stale")}</div>
        )}
        <Markdown className="source-text" text={source.text} origin="source" />
        <div className="source-id" title={t("source.id_hint")}>
          {t("source.id", { id: source.id })}
        </div>
      </div>
    </aside>
  );
}
