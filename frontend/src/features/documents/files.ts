/** Отбор документов из выбранных или перетащенных файлов. */

export const REGISTRY = "registry.csv";

function extension(name: string): string {
  const dot = name.lastIndexOf(".");
  return dot < 0 ? "" : name.slice(dot).toLowerCase();
}

export interface Picked {
  docs: File[];
  registry: File | null;
  /** Сколько файлов пропущено: не документы и не реестр. */
  ignored: number;
}

export function pickDocuments(files: File[], formats: string[]): Picked {
  const visible = files.filter((f) => !f.name.startsWith("."));
  const docs = visible.filter((f) => formats.includes(extension(f.name)));
  const registry = visible.find((f) => f.name.toLowerCase() === REGISTRY) ?? null;
  docs.sort((a, b) => a.name.localeCompare(b.name, "ru"));
  return { docs, registry, ignored: files.length - docs.length - (registry ? 1 : 0) };
}

function readAll(reader: FileSystemDirectoryReader): Promise<FileSystemEntry[]> {
  // readEntries отдаёт содержимое папки порциями: читаем, пока не вернётся пусто
  return new Promise((resolve, reject) => {
    const all: FileSystemEntry[] = [];
    const next = () =>
      reader.readEntries((batch) => {
        if (batch.length === 0) resolve(all);
        else {
          all.push(...batch);
          next();
        }
      }, reject);
    next();
  });
}

async function walk(entry: FileSystemEntry): Promise<File[]> {
  if (entry.isFile) {
    return [await new Promise<File>((resolve, reject) => (entry as FileSystemFileEntry).file(resolve, reject))];
  }
  const children = await readAll((entry as FileSystemDirectoryEntry).createReader());
  return (await Promise.all(children.map(walk))).flat();
}

/** Файлы из перетаскивания; папки раскрываются вместе с вложенными. */
export function filesFromDrop(data: DataTransfer): Promise<File[]> {
  // Элементы перетаскивания живут только во время события: забираем их до первого await
  const entries = Array.from(data.items)
    .filter((item) => item.kind === "file")
    .map((item) => item.webkitGetAsEntry?.() ?? null);
  const plain = Array.from(data.files);
  if (entries.length === 0 || entries.some((e) => e === null)) return Promise.resolve(plain);
  return Promise.all(entries.map((e) => walk(e as FileSystemEntry))).then((lists) => lists.flat());
}
