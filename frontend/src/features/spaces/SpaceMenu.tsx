import { useState } from "react";
import { useT } from "../../i18n";
import Confirm from "../../shared/Confirm";
import Icon from "../../shared/Icon";
import Menu, { type MenuItem } from "../../shared/Menu";
import NameInput from "../../shared/NameInput";
import type { SpaceInfo } from "./api";
import { documentsLabel } from "./labels";
import type { SpaceView } from "./SpaceBar";

/**
 * Строка под полем вопроса: кнопка пространства с меню его страниц и настроек. Меню показывает только
 * доступное человеку: пользователю пространства — «О пространстве», «Документы» и «Вопросы и ответы», владельцу — всё.
 * Строка видна и на страницах пространства, без поля вопроса.
 */
export default function SpaceMenu({
  space,
  contextHint,
  accessHint,
  uploading,
  locked,
  note,
  onView,
  onRename,
  onDelete,
}: {
  space: SpaceInfo;
  /** Что загружено в контекст: «справка, словарь (8)» или «не загружен». */
  contextHint: string;
  /** Кому открыто пространство: «Только владельцы». */
  accessHint: string;
  /** В пространство сейчас загружаются документы. */
  uploading: boolean;
  /** Идёт ответ или загрузка: удалять пространство нельзя. */
  locked: boolean;
  /** Подсказка справа: клавиши поля вопроса; null — поля вопроса на экране нет. */
  note: string | null;
  onView: (view: SpaceView) => void;
  onRename: (name: string) => Promise<void>;
  onDelete: () => Promise<void>;
}) {
  const t = useT();
  const [renaming, setRenaming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const owner = space.role === "owner";

  const documents: MenuItem = {
    key: "documents",
    label: t("space.documents"),
    hint: documentsLabel(space.documents),
    onSelect: () => onView("documents"),
  };
  const answers: MenuItem = {
    key: "answers",
    label: t("space.answers"),
    hint: space.answers > 0 ? t("answers.count", { count: space.answers }) : t("answers.none"),
    onSelect: () => onView("answers"),
  };
  const items: MenuItem[] = owner
    ? [
        documents,
        answers,
        { key: "context", label: t("space.context"), hint: contextHint, onSelect: () => onView("context") },
        { key: "access", label: t("space.access"), hint: accessHint, onSelect: () => onView("access") },
        { key: "model", label: t("space.model"), hint: space.model_title, onSelect: () => onView("model") },
        { key: "rename", label: t("action.rename"), separated: true, onSelect: () => setRenaming(true) },
        { key: "delete", label: t("space.delete"), danger: true, disabled: locked, onSelect: () => setDeleting(true) },
      ]
    : [{ key: "about", label: t("space.about"), onSelect: () => onView("about") }, documents, answers];

  return (
    <div className="space-foot">
      {deleting && (
        <Confirm className="space-confirm" onConfirm={onDelete} onCancel={() => setDeleting(false)}>
          {space.documents > 0
            ? t("space.delete_confirm_docs", { name: space.name, count: space.documents })
            : t("space.delete_confirm", { name: space.name })}
        </Confirm>
      )}
      <div className="space-foot-row">
        {renaming ? (
          <NameInput
            initial={space.name}
            placeholder={t("space.name")}
            onSubmit={async (name) => {
              await onRename(name);
              setRenaming(false);
            }}
            onCancel={() => setRenaming(false)}
          />
        ) : (
          <Menu
            label={t(owner ? "space.settings" : "space.menu", { name: space.name })}
            triggerClassName="chip-btn space-menu"
            placement="top-start"
            trigger={
              <>
                <Icon name="space" size={16} />
                <span className="space-menu-name">{space.name}</span>
                <Icon name="selector" size={14} />
              </>
            }
            items={items}
          />
        )}
        <span className="space-foot-meta">{uploading ? t("space.uploading") : documentsLabel(space.documents)}</span>
        {note && <span className="space-foot-note">{note}</span>}
      </div>
    </div>
  );
}
