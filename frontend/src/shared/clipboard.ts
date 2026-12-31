/**
 * Копирует текст в буфер обмена. Современный способ работает только на защищённом адресе (https или localhost);
 * если он недоступен или запрещён, текст копируется через временное поле. Бросает ошибку, если не вышло никак.
 */
export async function copyText(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text);
    return;
  } catch {
    // пробуем старый способ ниже
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  const before = document.activeElement;
  area.select();
  const copied = document.execCommand("copy");
  area.remove();
  if (before instanceof HTMLElement) before.focus();
  if (!copied) throw new Error("clipboard unavailable"); // текст ошибки не показывается: вызывающий пишет свой
}
