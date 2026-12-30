import { useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import type { ProjectInfo } from "../projects/api";
import { deleteDocument, fetchDocuments, uploadDocuments, type DocInfo } from "./api";
import { pickDocuments, type Picked } from "./files";
import { applyUploadEvent, type UploadState } from "./upload";

/**
 * Документы открытого проекта и загрузка новых.
 * reloadProjects перечитывает список проектов: счётчики в нём меняются после каждого документа.
 * uploadingElsewhere — название проекта в другой вкладке, куда сейчас идёт загрузка: сервер принимает
 * только одну загрузку за раз.
 */
export function useDocuments(
  project: ProjectInfo | null,
  formats: string[],
  reloadProjects: () => Promise<ProjectInfo[]>,
  uploadingElsewhere: string | null,
) {
  const projectId = project?.id ?? null;
  const [docs, setDocs] = useState<DocInfo[]>([]);
  const [upload, setUpload] = useState<UploadState | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  // Файлы пытались добавить, пока шла загрузка в другой вкладке: сообщение об этом уходит вместе с той загрузкой
  const [waiting, setWaiting] = useState(false);
  const openRef = useRef<number | null>(null);
  openRef.current = projectId;

  // Та загрузка закончилась — ждать больше нечего; следующая загрузка в другой вкладке сообщение не вернёт
  useEffect(() => {
    if (uploadingElsewhere === null) setWaiting(false);
  }, [uploadingElsewhere]);

  useEffect(() => {
    setDocs([]);
    if (projectId === null) return;
    let stale = false;
    fetchDocuments(projectId)
      .then((d) => !stale && setDocs(d))
      .catch((e) => !stale && setNotice(errorText(e)));
    return () => {
      stale = true;
    };
  }, [projectId]);

  async function refresh() {
    const list = await reloadProjects();
    const id = openRef.current;
    if (id !== null && list.some((p) => p.id === id)) setDocs(await fetchDocuments(id));
  }

  async function run(target: number, picked: Picked) {
    const update = (change: (u: UploadState) => UploadState) =>
      setUpload((u) => (u && u.projectId === target ? change(u) : u));
    let finished = false;
    try {
      await uploadDocuments(target, picked.registry ? [...picked.docs, picked.registry] : picked.docs, (ev) => {
        if (ev.type === "done" || ev.type === "fatal") finished = true;
        update((u) => applyUploadEvent(u, ev));
        // Документ доступен поиску сразу после своей загрузки — показываем его, не дожидаясь остальных
        if (ev.type === "file_done" || ev.type === "done") refresh().catch(() => {});
      });
      if (!finished) throw new Error("соединение с сервером прервалось до окончания загрузки");
    } catch (e) {
      update((u) => ({ ...u, active: false, error: errorText(e) }));
      refresh().catch(() => {});
    }
  }

  /** Отбирает документы из файлов и сразу начинает загрузку. Возвращает true, если она началась. */
  function add(files: File[]): boolean {
    if (!project || formats.length === 0) return false;
    if (uploadingElsewhere !== null) {
      setWaiting(true);
      return false;
    }
    setWaiting(false);
    if (upload?.active) {
      setNotice("Дождитесь окончания текущей загрузки: документы добавляются по очереди.");
      return false;
    }
    const picked = pickDocuments(files, formats);
    if (picked.docs.length === 0 && !picked.registry) {
      setNotice(`Среди выбранных файлов нет документов. Поддерживаются: ${formats.join(", ")}.`);
      return false;
    }
    setNotice(picked.ignored > 0 ? `Пропущено файлов других форматов: ${picked.ignored}.` : null);
    setUpload({
      projectId: project.id,
      active: true,
      notice: null,
      error: null,
      summary: null,
      items: picked.docs.map((f) => ({
        name: f.name.normalize("NFC"),
        status: "queued",
        progress: 0,
        chunks: null,
        message: null,
      })),
    });
    void run(project.id, picked);
    return true;
  }

  async function remove(id: string): Promise<void> {
    await deleteDocument(id);
    await refresh();
  }

  return {
    docs,
    /** Загрузка в открытый проект: идущая или только что законченная. */
    upload: upload && upload.projectId === projectId ? upload : null,
    /** Идёт загрузка в этот проект. */
    uploading: !!upload?.active,
    notice:
      waiting && uploadingElsewhere !== null
        ? `Дождитесь окончания загрузки в проект «${uploadingElsewhere}»: документы добавляются по очереди.`
        : notice,
    add,
    remove,
    dismissUpload: () => setUpload(null),
  };
}
