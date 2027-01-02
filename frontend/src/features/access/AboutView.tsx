import { useEffect } from "react";
import { useT } from "../../i18n";
import Notice from "../../shared/Notice";
import type { SpaceInfo } from "../spaces/api";
import type { AccessState } from "./useAccess";

/** Сколько людей и вопросов было в пространстве: «24 человека, 310 вопросов за месяц». */
export function usageLabel(t: ReturnType<typeof useT>, people: number, questions: number, days: number): string {
  const period = days === 30 ? t("catalog.month") : t("catalog.days", { count: days });
  if (people === 0) return t("catalog.unused", { period });
  return t("catalog.usage", {
    people: t("catalog.people", { count: people }),
    questions: t("catalog.questions", { count: questions }),
    period,
  });
}

/**
 * Страница «О пространстве» у пользователя пространства: описание, примеры вопросов, владельцы
 * и что из его вопросов увидят владельцы.
 */
export default function AboutView({
  space,
  access,
  onExample,
}: {
  space: SpaceInfo;
  access: AccessState;
  /** Подставляет пример в поле вопроса. */
  onExample: (question: string) => void;
}) {
  const t = useT();
  const { about, reload } = access;

  useEffect(() => {
    void reload();
  }, [reload]);

  if (!about) return access.error ? <Notice>{access.error}</Notice> : <div className="muted-note">{t("documents.loading")}</div>;

  return (
    <div className="context">
      <p className="about-text">{about.description || t("about.no_description")}</p>
      {about.examples.length > 0 && (
        <section className="context-section">
          <h2 className="context-title">{t("access.examples.label")}</h2>
          <div className="examples">
            {about.examples.map((example) => (
              <button key={example} className="example" disabled={space.documents === 0} onClick={() => onExample(example)}>
                {example}
              </button>
            ))}
          </div>
        </section>
      )}
      <section className="context-section">
        <dl className="facts">
          <dt>{t("about.owners")}</dt>
          <dd>{about.owners.join(", ")}</dd>
          <dt>{t("access.audience.title")}</dt>
          <dd>{t(about.audience === "listed" ? "access.audience.listed" : "access.audience.all")}</dd>
          <dt>{t("about.asked")}</dt>
          <dd>{usageLabel(t, about.people, about.questions, about.days)}</dd>
        </dl>
      </section>
      <section className="context-section">
        <h2 className="context-title">{t("about.privacy.title")}</h2>
        <p className="about-privacy">{t("about.privacy")}</p>
      </section>
    </div>
  );
}
