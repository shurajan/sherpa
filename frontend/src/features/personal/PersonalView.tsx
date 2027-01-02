import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { useT } from "../../i18n";
import Notice from "../../shared/Notice";
import { fetchDefaultContext, PERSONAL_MAX } from "./api";
import type { PersonalContext } from "./usePersonalContext";

/**
 * Страница «Мой контекст»: человек пишет, кто он и о чём его вопросы в этом пространстве.
 * Одно поле и две кнопки: сохранить и очистить. Пока контекста в пространстве нет, страница предлагает
 * заготовку из настроек — контекст по умолчанию; сам он к вопросам не прикладывается.
 */
export default function PersonalView({ personal }: { personal: PersonalContext }) {
  const t = useT();
  const [draft, setDraft] = useState(personal.text);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  // Заготовка читается при каждом открытии страницы: её могли только что поправить в настройках
  const [preset, setPreset] = useState("");
  useEffect(() => {
    let cancelled = false;
    fetchDefaultContext()
      .then((text) => !cancelled && setPreset(text))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  // Текст мог прийти с сервера уже после того, как страницу открыли
  useEffect(() => setDraft(personal.text), [personal.text]);

  const size = draft.trim().length;
  const changed = draft.trim() !== personal.text;

  async function save(next: string) {
    setBusy(true);
    setError(null);
    setSaved(false);
    try {
      await personal.save(next);
      setDraft(next.trim());
      setSaved(true);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className="context personal"
      onSubmit={(e) => {
        e.preventDefault();
        if (changed && size <= PERSONAL_MAX && !busy) void save(draft);
      }}
    >
      <p className="context-hint">{t("personal.lead")}</p>
      {preset && !personal.text && !draft.trim() && (
        <div className="personal-preset">
          <div className="personal-preset-title">{t("personal.preset")}</div>
          <p className="personal-preset-text">{preset}</p>
          <button className="btn btn-small" type="button" onClick={() => setDraft(preset)}>
            {t("personal.preset.use")}
          </button>
        </div>
      )}
      <textarea
        className="field"
        rows={5}
        autoFocus
        value={draft}
        aria-label={t("space.personal")}
        aria-describedby="personal-note"
        placeholder={t("personal.placeholder")}
        onChange={(e) => {
          setDraft(e.target.value);
          setSaved(false);
        }}
      />
      <div className="personal-actions">
        <button className="btn btn-primary" type="submit" disabled={!changed || size > PERSONAL_MAX || busy}>
          {busy ? t("answers.form.saving") : t("action.save")}
        </button>
        <button className="btn" type="button" disabled={(!personal.text && !draft) || busy} onClick={() => void save("")}>
          {t("personal.clear")}
        </button>
        <span className="sr-only" role="status">
          {saved ? t("personal.saved") : ""}
        </span>
        {saved && <span className="personal-saved">{t("personal.saved")}</span>}
        <span className={`personal-size ${size > PERSONAL_MAX ? "over" : ""}`}>
          {t("personal.size", { size, limit: PERSONAL_MAX })}
        </span>
      </div>
      {error && <Notice>{error}</Notice>}
      <p className="context-hint" id="personal-note">
        {t("personal.note")}
      </p>
    </form>
  );
}
