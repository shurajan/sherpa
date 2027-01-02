import { useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import { deleteGlossary, deleteNote, fetchContext, uploadGlossary, uploadNote, type SpaceContext } from "./api";

const EMPTY: SpaceContext = { note: null, terms: [], note_by: null, note_at: null, glossary_by: null, glossary_at: null };

/**
 * Справка и словарь открытого пространства. Любое изменение — это замена или удаление целиком.
 * spaceId пуст — контекст не читается: пользователю пространства он не показывается.
 */
export function useSpaceContext(spaceId: number | null) {
  const [context, setContext] = useState<SpaceContext>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const openRef = useRef<number | null>(null);
  openRef.current = spaceId;

  useEffect(() => {
    setContext(EMPTY);
    setError(null);
    if (spaceId === null) return;
    let stale = false;
    fetchContext(spaceId)
      .then((c) => !stale && setContext(c))
      .catch((e) => !stale && setError(errorText(e)));
    return () => {
      stale = true;
    };
  }, [spaceId]);

  /** Выполняет изменение и перечитывает контекст. Возвращает true, если оно прошло. */
  async function change(action: (id: number) => Promise<void>): Promise<boolean> {
    if (spaceId === null || busy) return false;
    setBusy(true);
    setError(null);
    try {
      await action(spaceId);
      const fresh = await fetchContext(spaceId);
      if (openRef.current === spaceId) setContext(fresh);
      return true;
    } catch (e) {
      if (openRef.current === spaceId) setError(errorText(e));
      return false;
    } finally {
      setBusy(false);
    }
  }

  return {
    note: context.note,
    terms: context.terms,
    /** Кто и когда менял справку и словарь. */
    changes: context,
    busy,
    error,
    uploadGlossary: (file: File) => change((id) => uploadGlossary(id, file)),
    removeGlossary: () => change(deleteGlossary),
    uploadNote: (file: File) => change((id) => uploadNote(id, file)),
    removeNote: () => change(deleteNote),
  };
}
