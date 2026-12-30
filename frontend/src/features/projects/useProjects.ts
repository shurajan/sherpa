import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { createProject, deleteProject, fetchProjects, renameProject, type ProjectInfo } from "./api";

/** Открытые вкладки: номера проектов по порядку. Ключа нет — приложение открыто в этом браузере впервые. */
const TABS_KEY = "sherpa.tabs";
/** Проект активной вкладки. */
const ACTIVE_KEY = "sherpa.project";

/** Вкладки, оставшиеся с прошлого раза; проекты, которых больше нет, пропускаются. */
function savedTabs(list: ProjectInfo[]): number[] {
  const exists = (id: unknown): id is number => list.some((p) => p.id === id);
  const raw = localStorage.getItem(TABS_KEY);
  if (raw === null) {
    // Вкладок ещё не было: открываем проект, выбранный в прошлый раз, иначе первый
    const before = Number(localStorage.getItem(ACTIVE_KEY));
    const first = exists(before) ? before : list[0]?.id;
    return first === undefined ? [] : [first];
  }
  try {
    const ids: unknown = JSON.parse(raw);
    return Array.isArray(ids) ? [...new Set(ids.filter(exists))] : [];
  } catch {
    return [];
  }
}

/**
 * Проекты и вкладки. Вкладка — открытый проект: закрыть её не значит удалить проект.
 * Набор вкладок и активная вкладка запоминаются в браузере.
 */
export function useProjects() {
  const [projects, setProjects] = useState<ProjectInfo[]>([]);
  const [tabs, setTabs] = useState<number[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function show(nextTabs: number[], nextActive: number | null) {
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
    show(tabs.includes(id) ? tabs : [...tabs, id], id);
  }

  /** Закрывает вкладку. Активной становится соседняя: та, что встала на её место, иначе последняя. */
  function close(id: number) {
    const at = tabs.indexOf(id);
    if (at < 0) return;
    const rest = tabs.filter((t) => t !== id);
    show(rest, activeId === id ? (rest[Math.min(at, rest.length - 1)] ?? null) : activeId);
  }

  /** Перечитывает список: счётчики документов меняются после каждой загрузки. */
  async function reload(): Promise<ProjectInfo[]> {
    const list = await fetchProjects();
    setProjects(list);
    return list;
  }

  /** Создаёт проект и открывает его в новой вкладке. */
  async function create(name: string): Promise<void> {
    const created = await createProject(name);
    setProjects((list) => [...list, created]);
    show([...tabs, created.id], created.id);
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

  const byId = new Map(projects.map((p) => [p.id, p]));
  const opened = tabs.flatMap((id) => byId.get(id) ?? []);
  return {
    projects,
    /** Проекты открытых вкладок, по порядку вкладок. */
    opened,
    /** Проекты без вкладки: их открывает меню «+». */
    closed: projects.filter((p) => !tabs.includes(p.id)),
    activeId,
    /** Список проектов получен: до этого нельзя сказать, что проектов нет. */
    loaded,
    error,
    open,
    close,
    reload,
    create,
    rename,
    remove,
  };
}
