import { useEffect, useRef, useState } from "react";
import { errorText } from "../../api/http";
import { t } from "../../i18n";
import type { SpaceInfo } from "../spaces/api";
import { deleteDocument, fetchDocuments, uploadDocuments, type DocInfo } from "./api";
import { pickDocuments, type Picked } from "./files";
import { applyUploadEvent, type UploadState } from "./upload";

/**
 * Документы открытого пространства и загрузка новых.
 * reloadSpaces перечитывает список пространств: счётчики в нём меняются после каждого документа.
 * uploadingElsewhere — название пространства в другой вкладке, куда сейчас идёт загрузка: сервер принимает
 * только одну загрузку за раз.
 */
export function useDocuments(
  space: SpaceInfo | null,
  formats: string[],
  reloadSpaces: () => Promise<SpaceInfo[]>,
  uploadingElsewhere: string | null,
) {
  const spaceId = space?.id ?? null;
  const [docs, setDocs] = useState<DocInfo[]>([]);
  const [upload, setUpload] = useState<UploadState | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  // Файлы пытались добавить, пока шла загрузка в другой вкладке: сообщение об этом уходит вместе с той загрузкой
  const [waiting, setWaiting] = useState(false);
  const openRef = useRef<number | null>(null);
  openRef.current = spaceId;

  // Та загрузка закончилась — ждать больше нечего; следующая загрузка в другой вкладке сообщение не вернёт
  useEffect(() => {
    if (uploadingElsewhere === null) setWaiting(false);
  }, [uploadingElsewhere]);

  useEffect(() => {
    setDocs([]);
    if (spaceId === null) return;
    let stale = false;
    fetchDocuments(spaceId)
      .then((d) => !stale && setDocs(d))
      .catch((e) => !stale && setNotice(errorText(e)));
    return () => {
      stale = true;
    };
  }, [spaceId]);

  async function refresh() {
    const list = await reloadSpaces();
    const id = openRef.current;
    if (id !== null && list.some((p) => p.id === id)) setDocs(await fetchDocuments(id));
  }

  async function run(target: number, picked: Picked) {
    const update = (change: (u: UploadState) => UploadState) =>
      setUpload((u) => (u && u.spaceId === target ? change(u) : u));
    let finished = false;
    try {
      await uploadDocuments(target, picked.registry ? [...picked.docs, picked.registry] : picked.docs, (ev) => {
        if (ev.type === "done" || ev.type === "fatal") finished = true;
        update((u) => applyUploadEvent(u, ev));
        // Документ доступен поиску сразу после своей загрузки — показываем его, не дожидаясь остальных
        if (ev.type === "file_done" || ev.type === "done") refresh().catch(() => {});
      });
      if (!finished) throw new Error(t("upload.interrupted"));
    } catch (e) {
      update((u) => ({ ...u, active: false, error: errorText(e) }));
      refresh().catch(() => {});
    }
  }

  /** Отбирает документы из файлов и сразу начинает загрузку. Возвращает true, если она началась. */
  function add(files: File[]): boolean {
    if (!space || formats.length === 0) return false;
    if (uploadingElsewhere !== null) {
      setWaiting(true);
      return false;
    }
    setWaiting(false);
    if (upload?.active) {
      setNotice(t("upload.wait_current"));
      return false;
    }
    const picked = pickDocuments(files, formats);
    if (picked.docs.length === 0 && !picked.registry) {
      setNotice(t("upload.no_documents", { formats: formats.join(", ") }));
      return false;
    }
    setNotice(picked.ignored > 0 ? t("upload.skipped", { count: picked.ignored }) : null);
    setUpload({
      spaceId: space.id,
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
    void run(space.id, picked);
    return true;
  }

  async function remove(id: string): Promise<void> {
    await deleteDocument(id);
    await refresh();
  }

  return {
    docs,
    /** Загрузка в открытое пространство: идущая или только что законченная. */
    upload: upload && upload.spaceId === spaceId ? upload : null,
    /** Идёт загрузка в это пространство. */
    uploading: !!upload?.active,
    notice:
      waiting && uploadingElsewhere !== null
        ? t("upload.wait_other", { name: uploadingElsewhere })
        : notice,
    add,
    remove,
    dismissUpload: () => setUpload(null),
  };
}
