/**
 * Переключатель из нескольких значений, где выбрано ровно одно и все варианты видны сразу.
 * Внутри — обычная группа радиокнопок: стрелки переключают, Tab уходит дальше.
 */
export default function Segmented<T extends string>({
  label,
  name,
  options,
  value,
  onChange,
}: {
  /** Название группы для чтения с экрана. */
  label: string;
  /** Имя группы радиокнопок: уникально на странице. */
  name: string;
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div className="segmented" role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <label key={o.value}>
          <input type="radio" name={name} checked={o.value === value} onChange={() => onChange(o.value)} />
          <span>{o.label}</span>
        </label>
      ))}
    </div>
  );
}
