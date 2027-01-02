import { useState } from "react";
import { errorText } from "../../api/http";
import { LANGUAGES, setLanguage, useLanguage, useT, type Key } from "../../i18n";
import Icon from "../../shared/Icon";
import Notice from "../../shared/Notice";
import Popover from "../../shared/Popover";
import Segmented from "../../shared/Segmented";
import { useTheme, type ThemeChoice } from "../../shared/theme";
import { useAuth } from "../auth/AuthGate";

const THEMES: { value: ThemeChoice; label: Key }[] = [
  { value: "system", label: "theme.system" },
  { value: "light", label: "theme.light" },
  { value: "dark", label: "theme.dark" },
];

/** Тема, язык и пользователь. Читаются при открытии настроек: кнопка «Настройки» есть у каждой вкладки пространства. */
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
 * Тема, язык, пользователь и выход. Имя пользователя видно на самой кнопке.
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
