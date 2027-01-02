import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { LANGUAGES, setLanguage, useLanguage, useT, type Key } from "../../i18n";
import Icon from "../../shared/Icon";
import Notice from "../../shared/Notice";
import Popover from "../../shared/Popover";
import Segmented from "../../shared/Segmented";
import { useTheme, type ThemeChoice } from "../../shared/theme";
import { useAuth } from "../auth/AuthGate";
import { fetchDefaultContext, PERSONAL_MAX, saveDefaultContext } from "../personal/api";

const THEMES: { value: ThemeChoice; label: Key }[] = [
  { value: "system", label: "theme.system" },
  { value: "light", label: "theme.light" },
  { value: "dark", label: "theme.dark" },
];

/**
 * Контекст по умолчанию: заготовка личного контекста. Модель её не получает: она предлагается в разделе
 * «Мой контекст» пространства, пока там пусто.
 */
function DefaultContext() {
  const t = useT();
  const [saved, setSaved] = useState<string | null>(null); // null — ещё не пришёл с сервера
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchDefaultContext()
      .then((text) => {
        if (cancelled) return;
        setSaved(text);
        setDraft(text);
      })
      .catch((e) => !cancelled && setError(errorText(e)));
    return () => {
      cancelled = true;
    };
  }, []);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      const text = await saveDefaultContext(draft);
      setSaved(text);
      setDraft(text);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const size = draft.trim().length;
  return (
    <>
      <label className="settings-label" htmlFor="default-context">
        {t("settings.context")}
      </label>
      <textarea
        id="default-context"
        className="field"
        rows={3}
        value={draft}
        disabled={saved === null}
        placeholder={t("personal.placeholder")}
        aria-describedby="default-context-note"
        onChange={(e) => setDraft(e.target.value)}
      />
      <div className="settings-note" id="default-context-note">
        {t("settings.context.note")}
      </div>
      <div className="personal-actions">
        <button
          className="btn btn-small"
          disabled={saved === null || draft.trim() === saved || size > PERSONAL_MAX || busy}
          onClick={save}
        >
          {t("action.save")}
        </button>
        <span className={`personal-size ${size > PERSONAL_MAX ? "over" : ""}`}>
          {t("personal.size", { size, limit: PERSONAL_MAX })}
        </span>
      </div>
      {error && <Notice compact>{error}</Notice>}
    </>
  );
}

/** Тема, язык, контекст по умолчанию и пользователь. Читаются при открытии настроек: кнопка «Настройки» есть у каждой вкладки пространства. */
function Settings() {
  const t = useT();
  const { user, signOut } = useAuth();
  const [leaving, setLeaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function leave() {
    setLeaving(true);
    setError(null);
    try {
      await signOut(); // экран входа заменит всё приложение вместе с этим окном
    } catch (e) {
      setError(errorText(e));
      setLeaving(false);
    }
  }

  const [theme, setTheme] = useTheme();
  const current = useLanguage();
  return (
    <div className="settings">
      <div className="settings-label">{t("settings.theme")}</div>
      <Segmented
        label={t("settings.theme")}
        name="theme"
        options={THEMES.map((o) => ({ value: o.value, label: t(o.label) }))}
        value={theme}
        onChange={setTheme}
      />
      <div className="settings-label">{t("settings.language")}</div>
      {/* Название языка — на нём самом: его ищет тот, кто не читает на языке интерфейса */}
      <Segmented
        label={t("settings.language")}
        name="language"
        options={LANGUAGES.map((l) => ({ value: l.code, label: l.name }))}
        value={current}
        onChange={setLanguage}
      />
      <DefaultContext />
      <div className="settings-label">{t("settings.user")}</div>
      <div className="settings-user">
        <div className="settings-user-name">{user.name}</div>
        {user.email && user.email !== user.name && <div className="settings-user-email">{user.email}</div>}
      </div>
      <button className="btn btn-small" disabled={leaving} onClick={leave}>
        {t("settings.sign_out")}
      </button>
      {error && <Notice compact>{error}</Notice>}
    </div>
  );
}

/**
 * Настройки, не зависящие от пространства, — внизу боковой панели: ими пользуются редко.
 * Тема, язык, контекст по умолчанию, пользователь и выход. Имя пользователя видно на самой кнопке.
 */
export default function SettingsMenu() {
  const t = useT();
  const { user } = useAuth();
  return (
    <Popover
      triggerClassName="nav-action"
      placement="top-start"
      trigger={
        <>
          <Icon name="settings" />
          {t("settings.title")}
          <span className="nav-action-note" title={user.name}>
            {user.name}
          </span>
        </>
      }
    >
      {() => <Settings />}
    </Popover>
  );
}
