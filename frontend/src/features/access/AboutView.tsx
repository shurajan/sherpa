import { useEffect, useState } from "react";
import { useT } from "../../i18n";
import Confirm from "../../shared/Confirm";
import NameInput from "../../shared/NameInput";
import Notice from "../../shared/Notice";
import type { SpaceInfo } from "../spaces/api";
import { Check, Description } from "./AboutEdit";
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
 * Страница «О пространстве»: описание, примеры вопросов и владельцы. Пользователю пространства она говорит,
 * что из его вопросов увидят владельцы. Владелец правит описание и примеры прямо здесь — там же, где их
 * читают, — и проверяет, находит ли каталог пространство; внизу — управление: переименовать и удалить.
 */
export default function AboutView({
  space,
  access,
  locked,
  onExample,
  onRename,
  onDelete,
}: {
  space: SpaceInfo;
  access: AccessState;
  /** Идёт ответ или загрузка: удалять пространство нельзя. */
  locked: boolean;
  /** Подставляет пример в поле вопроса. */
  onExample: (question: string) => void;
  onRename: (name: string) => Promise<void>;
  onDelete: () => Promise<void>;
}) {
  const t = useT();
  const owner = space.role === "owner";
  const [renaming, setRenaming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const { about, reload } = access;

  useEffect(() => {
    void reload();
  }, [reload]);

  if (!about) return access.error ? <Notice>{access.error}</Notice> : <div className="muted-note">{t("documents.loading")}</div>;

  return (
    <div className="context">
      {owner ? (
        <>
          <Description space={space} about={about} onSaved={access.setAbout} />
          <Check space={space} />
        </>
      ) : (
        <p className="about-text">{about.description || t("about.no_description")}</p>
      )}
      {!owner && about.examples.length > 0 && (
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
          <dd>
            {t(
              about.audience === "private"
                ? "access.audience.private"
                : about.audience === "listed"
                  ? "access.audience.listed"
                  : "access.audience.all",
            )}
          </dd>
          <dt>{t("about.asked")}</dt>
          <dd>{usageLabel(t, about.people, about.questions, about.days)}</dd>
        </dl>
      </section>
      {owner ? (
        <section className="context-section">
          <h2 className="context-title">{t("about.manage")}</h2>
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
          ) : deleting ? (
            <Confirm className="space-confirm" onConfirm={onDelete} onCancel={() => setDeleting(false)}>
              {space.documents > 0
                ? t("space.delete_confirm_docs", { name: space.name, count: space.documents })
                : t("space.delete_confirm", { name: space.name })}
            </Confirm>
          ) : (
            <div className="about-manage">
              <button className="btn btn-small" onClick={() => setRenaming(true)}>
                {t("action.rename")}
              </button>
              <button className="btn btn-small" disabled={locked} onClick={() => setDeleting(true)}>
                {t("space.delete")}
              </button>
            </div>
          )}
        </section>
      ) : (
        <section className="context-section">
          <h2 className="context-title">{t("about.privacy.title")}</h2>
          <p className="about-privacy">{t("about.privacy")}</p>
        </section>
      )}
    </div>
  );
}
