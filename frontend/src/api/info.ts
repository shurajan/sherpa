import { useEffect, useState } from "react";
import { errorText, jsonOrThrow, request } from "./http";

export interface Info {
  model: string;
  embed_model: string;
  formats: string[];
  /** Даёт ли каталог совет модели: какое пространство подходит вопросу. */
  advice: boolean;
  /** За сколько последних дней считаются вопросы пространства и ссылки на записи «вопрос — ответ». */
  popularity_days: number;
}

export async function fetchInfo(): Promise<Info> {
  return (await jsonOrThrow(await request("/api/info"))) as Info;
}

/** Сведения о сервере: модели и поддерживаемые форматы. Запрашиваются один раз при открытии. */
export function useInfo(): { info: Info | null; error: string | null } {
  const [info, setInfo] = useState<Info | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    fetchInfo()
      .then(setInfo)
      .catch((e) => setError(errorText(e)));
  }, []);
  return { info, error };
}
