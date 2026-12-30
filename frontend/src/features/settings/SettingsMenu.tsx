import Icon from "../../shared/Icon";
import Popover from "../../shared/Popover";
import Segmented from "../../shared/Segmented";
import { useTheme, type ThemeChoice } from "../../shared/theme";

const THEMES: { value: ThemeChoice; label: string }[] = [
  { value: "system", label: "Как в системе" },
  { value: "light", label: "Светлая" },
  { value: "dark", label: "Тёмная" },
];

/**
 * Настройки, не зависящие от проекта, — внизу боковой панели: ими пользуются редко.
 * Сейчас это тема; сюда же встанут язык и пользователь с выходом.
 */
export default function SettingsMenu() {
  const [theme, setTheme] = useTheme();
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
      {() => (
        <div className="settings">
          <div className="settings-label">Тема</div>
          <Segmented label="Тема" name="theme" options={THEMES} value={theme} onChange={setTheme} />
        </div>
      )}
    </Popover>
  );
}
