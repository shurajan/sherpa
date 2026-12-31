import { useCallback, useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import type { ProjectInfo } from "../projects/api";
import { fetchAbout, fetchAccess, type About, type Member } from "./api";

/**
 * Сведения о проекте: описание, владельцы и доступ. Владельцу — ещё люди проекта.
 * Перечитывается, когда у человека меняется роль или у проекта — доступ.
 */
export function useAccess(project: ProjectInfo) {
  const owner = project.role === "owner";
  const [about, setAbout] = useState<About | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [error, setError] = useState<string | null>(null);
  // Ответ на устаревший запрос не должен затереть более свежий
  const request = useRef(0);

  const reload = useCallback(async () => {
    const mine = ++request.current;
    try {
      if (owner) {
        const access = await fetchAccess(project.id);
        if (mine !== request.current) return;
        const { members: people, ...rest } = access;
        setAbout(rest);
        setMembers(people);
      } else {
        const found = await fetchAbout(project.id);
        if (mine !== request.current) return;
        setAbout(found);
        setMembers([]);
      }
      setError(null);
    } catch (e) {
      if (mine === request.current) setError(errorText(e));
    }
  }, [project.id, owner]);

  useEffect(() => {
    void reload();
  }, [reload, project.audience]);

  return { about, members, error, reload, setAbout, setMembers };
}

export type AccessState = ReturnType<typeof useAccess>;
