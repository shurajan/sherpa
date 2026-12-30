import { useEffect, useRef } from "react";
import Icon from "../../shared/Icon";
import { sourceMeta, type Source } from "../../shared/source";

/**
 * Источник ответа: фрагмент документа, на который сослалась модель, с реквизитами документа.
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
      aria-label="Источник ответа"
      tabIndex={-1}
      onKeyDown={(e) => {
        if (e.key === "Escape") close();
        if (e.key === "ArrowLeft") go(-1);
        if (e.key === "ArrowRight") go(1);
      }}
    >
      <div className="source-panel-head">
        <span className="source-panel-count" aria-live="polite">
          Источник {index + 1} из {sources.length}
        </span>
        <button
          className="icon-btn"
          title="Предыдущий источник"
          aria-label="Предыдущий источник"
          disabled={index === 0}
          onClick={() => go(-1)}
        >
          <Icon name="prev" />
        </button>
        <button
          className="icon-btn"
          title="Следующий источник"
          aria-label="Следующий источник"
          disabled={index === sources.length - 1}
          onClick={() => go(1)}
        >
          <Icon name="next" />
        </button>
        <button className="icon-btn" title="Закрыть" aria-label="Закрыть источник" onClick={close}>
          <Icon name="close" />
        </button>
      </div>
      <div className="source-panel-body" ref={body}>
        <h2 className="source-title">{source.title}</h2>
        <div className="source-meta">{sourceMeta(source)}</div>
        <div className="source-path">{source.path}</div>
        {source.stale && (
          <div className="source-stale-note">
            Документ изменён или удалён после ответа. Текст показан на момент ответа, в проекте этого фрагмента уже нет.
          </div>
        )}
        <div className="source-text">{source.text}</div>
        <div className="source-id" title="Под этим номером фрагмент виден в шагах поиска и в списке фрагментов документа">
          Фрагмент #{source.id}
        </div>
      </div>
    </aside>
  );
}
