import { LANGUAGES, setLanguage, useLanguage, useT, type Key } from "../../i18n";
import Icon from "../../shared/Icon";
import Popover from "../../shared/Popover";
import Segmented from "../../shared/Segmented";
import { useTheme, type ThemeChoice } from "../../shared/theme";

const THEMES: { value: ThemeChoice; label: Key }[] = [
  { value: "system", label: "theme.system" },
  { value: "light", label: "theme.light" },
  { value: "dark", label: "theme.dark" },
];

/** Тема и язык. Читаются при открытии настроек: кнопка «Настройки» есть у каждой вкладки проекта. */
function Settings() {
  const t = useT();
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
    </div>
  );
}

/**
 * Настройки, не зависящие от проекта, — внизу боковой панели: ими пользуются редко.
 * Сейчас это тема и язык; сюда же встанут пользователь и выход.
 */
export default function SettingsMenu() {
  const t = useT();
  return (
    <Popover
      triggerClassName="nav-action"
      placement="top-start"
      trigger={
        <>
          <Icon name="settings" />
          {t("settings.title")}
        </>
      }
    >
      {() => <Settings />}
    </Popover>
  );
}
