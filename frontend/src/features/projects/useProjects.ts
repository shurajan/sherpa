import { useEffect, useState } from "react";
import { errorText } from "../../api/http";
import { createProject, deleteProject, fetchProjects, renameProject, type ProjectInfo } from "./api";

const ACTIVE_KEY = "sherpa.project";

/** Список проектов и выбранный проект. Выбор запоминается в браузере. */
export function useProjects() {
  const [projects, setProjects] = useState<ProjectInfo[]>([]);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchProjects()
      .then((list) => {
        setProjects(list);
        const saved = Number(localStorage.getItem(ACTIVE_KEY));
        setActiveId((list.find((p) => p.id === saved) ?? list[0])?.id ?? null);
      })
      .catch((e) => setError(errorText(e)));
  }, []);

  function select(id: number | null) {
    setActiveId(id);
    if (id === null) localStorage.removeItem(ACTIVE_KEY);
    else localStorage.setItem(ACTIVE_KEY, String(id));
  }

  /** Перечитывает список: счётчики документов меняются после каждой загрузки. */
  async function reload(): Promise<ProjectInfo[]> {
    const list = await fetchProjects();
    setProjects(list);
    return list;
  }

  async function create(name: string): Promise<ProjectInfo> {
    const created = await createProject(name);
    setProjects((list) => [...list, created]);
    return created;
  }

  async function rename(id: number, name: string): Promise<void> {
    const renamed = await renameProject(id, name);
    setProjects((list) => list.map((p) => (p.id === id ? renamed : p)));
  }

  /** Удаляет проект и возвращает оставшиеся. */
  async function remove(id: number): Promise<ProjectInfo[]> {
    await deleteProject(id);
    const rest = projects.filter((p) => p.id !== id);
    setProjects(rest);
    return rest;
  }

  const active = projects.find((p) => p.id === activeId) ?? null;
  return { projects, active, activeId, error, select, reload, create, rename, remove };
}
