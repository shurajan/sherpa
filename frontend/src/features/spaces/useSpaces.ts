import { useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import { createSpace, deleteSpace, fetchSpaces, renameSpace, type SpaceInfo } from "./api";

/** Открытые вкладки: номера пространств по порядку. Ключа нет — человек здесь впервые: он начинает с каталога. */
const TABS_KEY = "sherpa.tabs";
/** Пространство активной вкладки. */
const ACTIVE_KEY = "sherpa.space";

/** Вкладки, оставшиеся с прошлого раза; пространства, которых больше нет, пропускаются. */
function savedTabs(list: SpaceInfo[]): number[] {
  const exists = (id: unknown): id is number => list.some((p) => p.id === id);
  try {
    const ids: unknown = JSON.parse(localStorage.getItem(TABS_KEY) ?? "[]");
    return Array.isArray(ids) ? [...new Set(ids.filter(exists))] : [];
  } catch {
    return [];
  }
}

/**
 * Пространства и вкладки. Пространства — все, что человек видит: свои и открытые ему. Вкладка — открытое
 * пространство: закрыть её не значит удалить пространство. Набор вкладок и активная вкладка запоминаются в браузере.
 */
export function useSpaces() {
  const [spaces, setSpaces] = useState<SpaceInfo[]>([]);
  const [tabs, setTabs] = useState<number[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Названия пространств, чьи вкладки закрылись сами: доступ закрыли или пространство удалил другой владелец
  const [lost, setLost] = useState<string[]>([]);
  const namesRef = useRef(new Map<number, string>());
  // То же, что tabs и activeId, но всегда свежее: список перечитывают и долгие операции — загрузка
  // документов, — начатые несколько отрисовок назад
  const tabsRef = useRef<number[]>([]);
  const activeRef = useRef<number | null>(null);

  function show(nextTabs: number[], nextActive: number | null) {
    tabsRef.current = nextTabs;
    activeRef.current = nextActive;
    setTabs(nextTabs);
    setActiveId(nextActive);
    localStorage.setItem(TABS_KEY, JSON.stringify(nextTabs));
    if (nextActive === null) localStorage.removeItem(ACTIVE_KEY);
    else localStorage.setItem(ACTIVE_KEY, String(nextActive));
  }

  useEffect(() => {
    fetchSpaces()
      .then((list) => {
        setSpaces(list);
        const open = savedTabs(list);
        const before = Number(localStorage.getItem(ACTIVE_KEY));
        show(open, open.includes(before) ? before : (open[0] ?? null));
        setLoaded(true);
      })
      .catch((e) => setError(errorText(e)));
  }, []);

  /** Открывает пространство во вкладке; если она уже есть — переходит на неё. */
  function open(id: number) {
    const now = tabsRef.current;
    show(now.includes(id) ? now : [...now, id], id);
  }

  /** Закрывает вкладку. Активной становится соседняя: та, что встала на её место, иначе последняя. */
  function close(id: number) {
    const now = tabsRef.current;
    const at = now.indexOf(id);
    if (at < 0) return;
    const rest = now.filter((t) => t !== id);
    const active = activeRef.current;
    show(rest, active === id ? (rest[Math.min(at, rest.length - 1)] ?? null) : active);
  }

  /**
   * Перечитывает список: счётчики документов меняются после каждой загрузки, а доступ к пространству
   * могут закрыть. Вкладка пространства, которого в списке больше нет, закрывается.
   */
  async function reload(): Promise<SpaceInfo[]> {
    const list = await fetchSpaces();
    setSpaces(list);
    const alive = tabsRef.current.filter((id) => list.some((p) => p.id === id));
    if (alive.length !== tabsRef.current.length) {
      const gone = tabsRef.current.filter((id) => !alive.includes(id)).flatMap((id) => namesRef.current.get(id) ?? []);
      setLost((names) => [...names, ...gone]);
      const active = activeRef.current;
      show(alive, active !== null && alive.includes(active) ? active : (alive[0] ?? null));
    }
    return list;
  }

  /** Создаёт пространство и открывает его в новой вкладке. */
  async function create(name: string): Promise<void> {
    const created = await createSpace(name);
    setSpaces((list) => [...list, created]);
    show([...tabsRef.current, created.id], created.id);
  }

  async function rename(id: number, name: string): Promise<void> {
    const renamed = await renameSpace(id, name);
    setSpaces((list) => list.map((p) => (p.id === id ? renamed : p)));
  }

  /** Удаляет пространство и закрывает его вкладку. */
  async function remove(id: number): Promise<void> {
    await deleteSpace(id);
    setSpaces((list) => list.filter((p) => p.id !== id));
    close(id);
  }

  for (const p of spaces) namesRef.current.set(p.id, p.name);
  const byId = new Map(spaces.map((p) => [p.id, p]));
  const opened = tabs.flatMap((id) => byId.get(id) ?? []);
  return {
    spaces,
    /** Пространства открытых вкладок, по порядку вкладок. */
    opened,
    activeId,
    /** Список пространств получен: до этого нельзя сказать, что пространств нет. */
    loaded,
    error,
    /** Названия пространств, чьи вкладки закрылись сами: человек потерял к ним доступ. */
    lost,
    dismissLost: () => setLost([]),
    open,
    close,
    reload,
    create,
    rename,
    remove,
  };
}
