import { useCallback, useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import type { SpaceInfo } from "../spaces/api";
import { fetchAbout, fetchAccess, type About, type Member } from "./api";

/**
 * Сведения о пространстве: описание, владельцы и доступ. Владельцу — ещё люди пространства.
 * Перечитывается, когда у человека меняется роль или у пространства — доступ.
 */
export function useAccess(space: SpaceInfo) {
  const owner = space.role === "owner";
  const [about, setAbout] = useState<About | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  const [error, setError] = useState<string | null>(null);
  // Ответ на устаревший запрос не должен затереть более свежий
  const request = useRef(0);

  const reload = useCallback(async () => {
    const mine = ++request.current;
    try {
      if (owner) {
        const access = await fetchAccess(space.id);
        if (mine !== request.current) return;
        const { members: people, ...rest } = access;
        setAbout(rest);
        setMembers(people);
      } else {
        const found = await fetchAbout(space.id);
        if (mine !== request.current) return;
        setAbout(found);
        setMembers([]);
      }
      setError(null);
    } catch (e) {
      if (mine === request.current) setError(errorText(e));
    }
  }, [space.id, owner]);

  useEffect(() => {
    void reload();
  }, [reload, space.audience]);

  return { about, members, error, reload, setAbout, setMembers };
}

export type AccessState = ReturnType<typeof useAccess>;
