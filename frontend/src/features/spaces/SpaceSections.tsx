import { useT } from "../../i18n";
import Icon, { type IconName } from "../../shared/Icon";
import { shortModel } from "../../shared/model";
import type { SpaceInfo } from "./api";
import type { SpaceView } from "./SpaceBar";

/**
 * Разделы пространства в верхней части боковой панели: строка со значком, названием и значением справа.
 * Раздел открывается на месте диалога. Пользователь пространства видит только доступное ему; модель
 * видят все, а меняет её владелец — у пользователя эта строка не нажимается.
 */
export default function SpaceSections({
  space,
  view,
  contextHint,
  accessHint,
  personal,
  uploading,
  onView,
}: {
  space: SpaceInfo;
  view: SpaceView;
  /** Что загружено в справку и словарь: «справка, словарь (8)» или «не загружен». */
  contextHint: string;
  /** Кому открыто пространство: «Только владельцы». */
  accessHint: string;
  /** Личный контекст человека; пустая строка — не задан. */
  personal: string;
  /** В пространство сейчас загружаются документы. */
  uploading: boolean;
  onView: (view: SpaceView) => void;
}) {
  const t = useT();
  const owner = space.role === "owner";
  const model = space.model_title ? shortModel(space.model_title) : "";

  const row = (key: SpaceView, icon: IconName, label: string, value: string, title?: string) => (
    <button
      key={key}
      className="nav-action"
      aria-current={view === key ? "page" : undefined}
      title={title}
      onClick={() => onView(key)}
    >
      <Icon name={icon} />
      {label}
      {value && <span className="nav-action-note">{value}</span>}
    </button>
  );

  return (
    <nav className="space-sections" aria-label={t("space.sections", { name: space.name })}>
      {row("documents", "sources", t("space.documents"), uploading ? t("space.uploading") : String(space.documents))}
      {row("answers", "answers", t("space.answers"), space.answers > 0 ? String(space.answers) : "")}
      {owner && row("context", "glossary", t("space.context"), "", contextHint)}
      {owner ? (
        row("model", "model", t("space.model"), model, space.model_title ?? undefined)
      ) : (
        <div className="nav-action nav-fact" title={t("space.model.fixed", { model: space.model_title ?? "" })}>
          <Icon name="model" />
          {t("space.model")}
          <span className="nav-action-note">{model}</span>
        </div>
      )}
      {owner && row("access", "access", t("space.access"), "", accessHint)}
      {row("personal", "person", t("space.personal"), personal || t("personal.none"), personal || undefined)}
      {row("about", "about", t("space.about"), "")}
    </nav>
  );
}
