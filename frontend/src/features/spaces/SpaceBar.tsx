import { useT, type Key } from "../../i18n";
import Icon from "../../shared/Icon";
import type { SpaceInfo } from "./api";

/** Что показано в центре вкладки пространства. */
export type SpaceView = "chat" | "documents" | "answers" | "context" | "access" | "model" | "personal" | "about";

/** Страницы владельца: пользователю пространства они не открываются. */
export const OWNER_VIEWS: SpaceView[] = ["context", "access", "model"];

const PAGE: Record<Exclude<SpaceView, "chat">, Key> = {
  documents: "space.documents",
  answers: "space.answers",
  context: "space.context",
  access: "space.access",
  model: "space.model",
  personal: "space.personal",
  about: "space.about",
};

/**
 * Строка под вкладками: полное название пространства и то, что сейчас открыто в его вкладке, —
 * диалог или страница пространства. Во вкладке название обрезано, здесь оно целиком.
 */
export default function SpaceBar({
  space,
  view,
  dialog,
  onBack,
}: {
  space: SpaceInfo;
  view: SpaceView;
  /** Название открытого диалога. */
  dialog: string;
  /** Возвращает со страницы пространства к диалогу. */
  onBack: () => void;
}) {
  const t = useT();
  const where = view === "chat" ? dialog : t(PAGE[view]);
  return (
    <div className="space-bar">
      <h1 className="space-bar-name" title={space.name}>
        {space.name}
      </h1>
      <Icon name="next" size={14} />
      <span className="space-bar-where" title={where}>
        {where}
      </span>
      {view !== "chat" && (
        <button className="btn btn-small" onClick={onBack}>
          {t("space.back")}
        </button>
      )}
    </div>
  );
}
