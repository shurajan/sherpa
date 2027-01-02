import { useRef, useState } from "react";
import { errorText } from "../api/http";
import Notice from "./Notice";

/** Поле для названия пространства или диалога: Enter или потеря фокуса сохраняют, Escape отменяет. */
export default function NameInput({
  initial,
  placeholder,
  onSubmit,
  onCancel,
}: {
  initial: string;
  placeholder: string;
  onSubmit: (name: string) => Promise<void>;
  onCancel: () => void;
}) {
  const [value, setValue] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Enter и потеря фокуса приходят подряд: без флажка название сохранилось бы дважды
  const sent = useRef(false);

  async function submit() {
    const name = value.trim();
    if (sent.current) return;
    if (!name || name === initial) return onCancel();
    sent.current = true;
    setBusy(true);
    setError(null);
    try {
      await onSubmit(name);
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
      sent.current = false;
    }
  }

  return (
    <div className="space-edit">
      <input
        autoFocus
        value={value}
        maxLength={200}
        disabled={busy}
        placeholder={placeholder}
        aria-label={placeholder}
        onChange={(e) => setValue(e.target.value)}
        onFocus={(e) => e.target.select()}
        onKeyDown={(e) => {
          if (e.key === "Enter") submit();
          if (e.key === "Escape") onCancel();
        }}
        onBlur={() => !sent.current && !error && submit()}
      />
      {error && <Notice compact>{error}</Notice>}
    </div>
  );
}
