import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { formatDay, useT } from "../../i18n";
import Notice from "../../shared/Notice";
import Segmented from "../../shared/Segmented";
import type { Audience, SpaceInfo } from "../spaces/api";
import { setAudience } from "./api";
import People from "./People";
import type { AccessState } from "./useAccess";

/** Кто и когда менял: «Изменено: Анна, 12.03.2026». Нечего сказать — null. */
export function changedLabel(t: ReturnType<typeof useT>, by: string | null, at: string | null): string | null {
  if (!at) return null;
  return by ? t("changed.by", { name: by, date: formatDay(at) }) : t("changed.at", { date: formatDay(at) });
}

/**
 * Страница «Доступ»: кому открыто пространство и люди пространства. Доступна только владельцам.
 * Описание пространства владелец правит там же, где его читают, — в разделе «О пространстве».
 */
export default function AccessView({
  space,
  access,
  reloadSpaces,
}: {
  space: SpaceInfo;
  access: AccessState;
  /** Доступ и роль меняют список пространств: вкладка, карточка и меню читают их оттуда. */
  reloadSpaces: () => Promise<SpaceInfo[]>;
}) {
  const t = useT();
  const { about, members, reload } = access;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Страницу открыли: люди и описание могли измениться у другого владельца
  useEffect(() => {
    void reload();
  }, [reload]);

  if (!about) return access.error ? <Notice>{access.error}</Notice> : <div className="muted-note">{t("documents.loading")}</div>;

  async function open(audience: Audience) {
    if (busy || audience === about!.audience) return;
    setBusy(true);
    setError(null);
    try {
      access.setAbout(await setAudience(space.id, audience));
      await reloadSpaces();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="context">
      <section className="context-section context-section-first">
        <h2 className="context-title">{t("access.audience.title")}</h2>
        <div className="access-audience">
          <Segmented
            label={t("access.audience.title")}
            name={`audience-${space.id}`}
            options={[
              { value: "private", label: t("access.audience.private") },
              { value: "listed", label: t("access.audience.listed") },
              { value: "all", label: t("access.audience.all") },
            ]}
            value={about.audience}
            onChange={open}
          />
        </div>
        <p className="context-hint">
          {t(
            about.audience === "private"
              ? "access.audience.private.hint"
              : about.audience === "listed"
                ? "access.audience.listed.hint"
                : "access.audience.all.hint",
          )}
        </p>
        {error && <Notice className="docs-notice">{error}</Notice>}
      </section>
      <section className="context-section">
        <h2 className="context-title">{t("access.people.title")}</h2>
        <p className="context-hint">
          {t("access.people.hint")}{" "}
          {about.audience === "private"
            ? t("access.people.private_note")
            : about.audience === "all"
              ? t("access.people.all_note")
              : ""}
        </p>
        <People
          space={space}
          members={members}
          onChanged={(next, me) => {
            access.setMembers(next);
            // Роль самого человека изменилась: меню и страницы пространства берут её из списка пространств
            if (me) void reloadSpaces().catch(() => undefined);
          }}
        />
      </section>
    </div>
  );
}
