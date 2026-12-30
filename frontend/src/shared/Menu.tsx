import type { KeyboardEvent, ReactNode } from "react";
import Icon from "./Icon";
import Popover, { type Placement } from "./Popover";

export interface MenuItem {
  key: string;
  label: ReactNode;
  /** Вторая строка пункта: пояснение мелким текстом. */
  hint?: ReactNode;
  onSelect: () => void;
  /** Необратимое действие: пункт выделен цветом опасности. */
  danger?: boolean;
  disabled?: boolean;
  /** Пункт — один из вариантов выбора; true у выбранного. */
  current?: boolean;
  /** Линия над пунктом: отделяет действие от списка вариантов. */
  separated?: boolean;
}

/** Стрелки, Home и End переводят фокус между доступными пунктами. */
export function moveFocus(e: KeyboardEvent<HTMLDivElement>) {
  const step = { ArrowDown: 1, ArrowUp: -1, Home: 0, End: 0 }[e.key];
  if (step === undefined) return;
  e.preventDefault();
  const items = Array.from(e.currentTarget.querySelectorAll<HTMLElement>("button:not(:disabled)"));
  if (items.length === 0) return;
  const at = items.indexOf(document.activeElement as HTMLElement);
  const next = e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : (at + step + items.length) % items.length;
  items[next].focus();
}

/**
 * Меню действий за кнопкой: редкие и необратимые действия не лежат на виду.
 * Оно же — выбор одного варианта из списка, если у пунктов задан current.
 */
export default function Menu({
  items,
  ...popover
}: {
  items: MenuItem[];
  label?: string;
  trigger: ReactNode;
  triggerClassName?: string;
  placement?: Placement;
  matchWidth?: boolean;
  disabled?: boolean;
}) {
  return (
    <Popover {...popover}>
      {(close) => (
        <div className="menu" role="menu" onKeyDown={moveFocus}>
          {items.map((item) => (
            <button
              key={item.key}
              type="button"
              role={item.current === undefined ? "menuitem" : "menuitemradio"}
              aria-checked={item.current}
              className={`menu-item ${item.danger ? "menu-item-danger" : ""} ${item.separated ? "menu-item-separated" : ""}`}
              disabled={item.disabled}
              onClick={() => {
                close();
                item.onSelect();
              }}
            >
              <span className="menu-item-text">
                <span className="menu-item-label">{item.label}</span>
                {item.hint && <span className="menu-item-hint">{item.hint}</span>}
              </span>
              {item.current && <Icon name="check" size={16} />}
            </button>
          ))}
        </div>
      )}
    </Popover>
  );
}
