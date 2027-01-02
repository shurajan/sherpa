import type { ReactNode } from "react";
import { useT } from "../../i18n";
import type { SpaceInfo } from "./api";
import { documentsLabel } from "./labels";

/**
 * Страница пространства: то, что настраивают редко, — документы или контекст команды.
 * Открывается из меню пространства вместо диалога; что именно открыто, написано в строке под вкладками.
 */
export default function SpacePage({
  space,
  children,
}: {
  space: SpaceInfo;
  children: ReactNode;
}) {
  const t = useT();
  return (
    <div className="page-scroll">
      <div className="page-inner">
        <div className="page-meta">
          <span>{documentsLabel(space.documents)}</span>
          {space.chunks > 0 && <span>{t("fragments.count", { count: space.chunks })}</span>}
          {space.answers > 0 && <span>{t("answers.count", { count: space.answers })}</span>}
          <span>{t("page.model", { model: space.model_title })}</span>
        </div>
        {children}
      </div>
    </div>
  );
}
