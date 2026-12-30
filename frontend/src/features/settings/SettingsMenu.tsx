import Icon from "../../shared/Icon";
import Popover from "../../shared/Popover";
import Segmented from "../../shared/Segmented";
import { useTheme, type ThemeChoice } from "../../shared/theme";

const THEMES: { value: ThemeChoice; label: string }[] = [
  { value: "system", label: "Как в системе" },
  { value: "light", label: "Светлая" },
  { value: "dark", label: "Тёмная" },
];

/** Выбор темы. Читается при открытии настроек: кнопка «Настройки» есть у каждой вкладки проекта. */
function ThemeSetting() {
  const [theme, setTheme] = useTheme();
  return (
    <div className="settings">
      <div className="settings-label">Тема</div>
      <Segmented label="Тема" name="theme" options={THEMES} value={theme} onChange={setTheme} />
    </div>
  );
}

/**
 * Настройки, не зависящие от проекта, — внизу боковой панели: ими пользуются редко.
 * Сейчас это тема; сюда же встанут язык и пользователь с выходом.
 */
export default function SettingsMenu() {
  return (
    <Popover
      triggerClassName="nav-action"
      placement="top-start"
      trigger={
        <>
          <Icon name="settings" />
          Настройки
        </>
      }
    >
      {() => <ThemeSetting />}
    </Popover>
  );
}
