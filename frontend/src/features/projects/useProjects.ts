import { useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import { createProject, deleteProject, fetchProjects, renameProject, type ProjectInfo } from "./api";

/** Открытые вкладки: номера проектов по порядку. Ключа нет — человек здесь впервые: он начинает с каталога. */
const TABS_KEY = "sherpa.tabs";
/** Проект активной вкладки. */
const ACTIVE_KEY = "sherpa.project";

/** Вкладки, оставшиеся с прошлого раза; проекты, которых больше нет, пропускаются. */
function savedTabs(list: ProjectInfo[]): number[] {
  const exists = (id: unknown): id is number => list.some((p) => p.id === id);
  try {
    const ids: unknown = JSON.parse(localStorage.getItem(TABS_KEY) ?? "[]");
    return Array.isArray(ids) ? [...new Set(ids.filter(exists))] : [];
  } catch {
    return [];
  }
}

/**
 * Проекты и вкладки. Проекты — все, что человек видит: свои и открытые ему. Вкладка — открытый
 * проект: закрыть её не значит удалить проект. Набор вкладок и активная вкладка запоминаются в браузере.
 */
export function useProjects() {
  const [projects, setProjects] = useState<ProjectInfo[]>([]);
  const [tabs, setTabs] = useState<number[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Названия проектов, чьи вкладки закрылись сами: доступ закрыли или проект удалил другой владелец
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
    fetchProjects()
      .then((list) => {
        setProjects(list);
        const open = savedTabs(list);
        const before = Number(localStorage.getItem(ACTIVE_KEY));
        show(open, open.includes(before) ? before : (open[0] ?? null));
        setLoaded(true);
      })
      .catch((e) => setError(errorText(e)));
  }, []);

  /** Открывает проект во вкладке; если она уже есть — переходит на неё. */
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
   * Перечитывает список: счётчики документов меняются после каждой загрузки, а доступ к проекту
   * могут закрыть. Вкладка проекта, которого в списке больше нет, закрывается.
   */
  async function reload(): Promise<ProjectInfo[]> {
    const list = await fetchProjects();
    setProjects(list);
    const alive = tabsRef.current.filter((id) => list.some((p) => p.id === id));
    if (alive.length !== tabsRef.current.length) {
      const gone = tabsRef.current.filter((id) => !alive.includes(id)).flatMap((id) => namesRef.current.get(id) ?? []);
      setLost((names) => [...names, ...gone]);
      const active = activeRef.current;
      show(alive, active !== null && alive.includes(active) ? active : (alive[0] ?? null));
    }
    return list;
  }

  /** Создаёт проект и открывает его в новой вкладке. */
  async function create(name: string): Promise<void> {
    const created = await createProject(name);
    setProjects((list) => [...list, created]);
    show([...tabsRef.current, created.id], created.id);
  }

  async function rename(id: number, name: string): Promise<void> {
    const renamed = await renameProject(id, name);
    setProjects((list) => list.map((p) => (p.id === id ? renamed : p)));
  }

  /** Удаляет проект и закрывает его вкладку. */
  async function remove(id: number): Promise<void> {
    await deleteProject(id);
    setProjects((list) => list.filter((p) => p.id !== id));
    close(id);
  }

  for (const p of projects) namesRef.current.set(p.id, p.name);
  const byId = new Map(projects.map((p) => [p.id, p]));
  const opened = tabs.flatMap((id) => byId.get(id) ?? []);
  return {
    projects,
    /** Проекты открытых вкладок, по порядку вкладок. */
    opened,
    activeId,
    /** Список проектов получен: до этого нельзя сказать, что проектов нет. */
    loaded,
    error,
    /** Названия проектов, чьи вкладки закрылись сами: человек потерял к ним доступ. */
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
