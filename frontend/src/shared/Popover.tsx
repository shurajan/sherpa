import { useEffect, useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

export type Placement = "bottom-start" | "bottom-end" | "top-start";

const GAP = 4; // зазор между кнопкой и окном
const EDGE = 8; // ближе к краю экрана окно не подходит

/**
 * Кнопка и всплывающее окно под ней: меню, выбор пространства, настройки.
 * Закрывается щелчком мимо, клавишей Escape, прокруткой страницы и уходом фокуса.
 * Окно привязано к экрану, а не к родителю: прокручиваемый список его не обрезает.
 */
export default function Popover({
  label,
  trigger,
  triggerClassName,
  className,
  placement = "bottom-start",
  matchWidth,
  disabled,
  children,
}: {
  /** Название кнопки для чтения с экрана и подсказки; не нужно, если в кнопке есть текст. */
  label?: string;
  trigger: ReactNode;
  triggerClassName?: string;
  className?: string;
  placement?: Placement;
  /** Окно не уже кнопки. */
  matchWidth?: boolean;
  disabled?: boolean;
  /** Содержимое окна; close закрывает его и возвращает фокус на кнопку. */
  children: (close: () => void) => ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const [style, setStyle] = useState<CSSProperties | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);

  function close() {
    setOpen(false);
    button.current?.focus();
  }

  useLayoutEffect(() => {
    if (!open || !button.current || !panel.current) {
      setStyle(null);
      return;
    }
    const b = button.current.getBoundingClientRect();
    const minWidth = matchWidth ? b.width : undefined;
    const width = Math.max(panel.current.offsetWidth, minWidth ?? 0);
    const height = panel.current.offsetHeight;
    let top = placement === "top-start" ? b.top - height - GAP : b.bottom + GAP;
    if (top + height > window.innerHeight - EDGE) top = b.top - height - GAP; // снизу не помещается — открываем вверх
    top = Math.max(EDGE, Math.min(top, window.innerHeight - height - EDGE));
    let left = placement === "bottom-end" ? b.right - width : b.left;
    left = Math.max(EDGE, Math.min(left, window.innerWidth - width - EDGE));
    setStyle({ top, left, minWidth });
    // Фокус уходит в окно: на выбранное значение, иначе на первый пункт
    const first = panel.current.querySelector<HTMLElement>(
      '[aria-checked="true"], input:checked, [role^="menuitem"]:not(:disabled), button:not(:disabled), input',
    );
    first?.focus();
  }, [open, placement, matchWidth]);

  useEffect(() => {
    if (!open) return;
    const inside = (target: EventTarget | null) =>
      target instanceof Node && (panel.current?.contains(target) || button.current?.contains(target));
    const onPointer = (e: MouseEvent) => {
      if (!inside(e.target)) setOpen(false);
    };
    const onScroll = (e: Event) => {
      if (!(e.target instanceof Node && panel.current?.contains(e.target))) setOpen(false);
    };
    const onResize = () => setOpen(false);
    document.addEventListener("mousedown", onPointer);
    window.addEventListener("scroll", onScroll, true);
    window.addEventListener("resize", onResize);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      window.removeEventListener("scroll", onScroll, true);
      window.removeEventListener("resize", onResize);
    };
  }, [open]);

  return (
    <>
      <button
        ref={button}
        type="button"
        className={triggerClassName}
        title={label}
        aria-label={label}
        aria-haspopup="true"
        aria-expanded={open}
        disabled={disabled}
        onClick={() => setOpen((o) => !o)}
      >
        {trigger}
      </button>
      {open && (
        <div
          ref={panel}
          className={`popover ${className ?? ""}`}
          style={style ?? { top: 0, left: 0 }} // до отрисовки место считает эффект выше
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              e.stopPropagation();
              close();
            }
          }}
          onBlur={(e) => {
            // Фокус ушёл клавишей Tab за пределы окна. Щелчок мимо ловит обработчик документа.
            const next = e.relatedTarget;
            if (next instanceof Node && !panel.current?.contains(next) && !button.current?.contains(next)) setOpen(false);
          }}
        >
          {children(close)}
        </div>
      )}
    </>
  );
}
