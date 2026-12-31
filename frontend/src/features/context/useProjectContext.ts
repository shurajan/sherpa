import { useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import { deleteGlossary, deleteNote, fetchContext, uploadGlossary, uploadNote, type ProjectContext } from "./api";

const EMPTY: ProjectContext = { note: null, terms: [], note_by: null, note_at: null, glossary_by: null, glossary_at: null };

/**
 * Справка и словарь открытого проекта. Любое изменение — это замена или удаление целиком.
 * projectId пуст — контекст не читается: пользователю проекта он не показывается.
 */
export function useProjectContext(projectId: number | null) {
  const [context, setContext] = useState<ProjectContext>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const openRef = useRef<number | null>(null);
  openRef.current = projectId;

  useEffect(() => {
    setContext(EMPTY);
    setError(null);
    if (projectId === null) return;
    let stale = false;
    fetchContext(projectId)
      .then((c) => !stale && setContext(c))
      .catch((e) => !stale && setError(errorText(e)));
    return () => {
      stale = true;
    };
  }, [projectId]);

  /** Выполняет изменение и перечитывает контекст. Возвращает true, если оно прошло. */
  async function change(action: (id: number) => Promise<void>): Promise<boolean> {
    if (projectId === null || busy) return false;
    setBusy(true);
    setError(null);
    try {
      await action(projectId);
      const fresh = await fetchContext(projectId);
      if (openRef.current === projectId) setContext(fresh);
      return true;
    } catch (e) {
      if (openRef.current === projectId) setError(errorText(e));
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
