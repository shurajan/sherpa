import type { ReactNode } from "react";
import { useT, type Key } from "../i18n";

export type NoticeKind = "error" | "warning";

const ICON_LABEL: Record<NoticeKind, Key> = { error: "notice.error", warning: "notice.warning" };

/**
 * Единый вид сообщения об ошибке или предупреждения. Значок различает их формой, а не только цветом.
 * compact — строка без рамки рядом с действием, к которому сообщение относится (поле, подтверждение, оценка).
 */
export default function Notice({
  kind = "error",
  compact,
  className,
  children,
}: {
  kind?: NoticeKind;
  compact?: boolean;
  className?: string;
  children: ReactNode;
}) {
  const t = useT();
  return (
    <div
      className={`notice notice-${kind} ${compact ? "notice-compact" : ""} ${className ?? ""}`}
      role={kind === "error" ? "alert" : "status"}
    >
      <span className="notice-icon" role="img" aria-label={t(ICON_LABEL[kind])}>
        !
      </span>
      <span className="notice-text">{children}</span>
    </div>
  );
}
