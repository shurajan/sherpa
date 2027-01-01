import { json, jsonOrThrow, request } from "../../api/http";
import type { ProjectInfo } from "../projects/api";

/** Модель каталога глазами проекта: что это за модель и сколько её ответов в этом проекте люди передали владельцам. */
export interface ModelChoice {
  id: string;
  title: string;
  description: string;
  answers: number;
  /** Сколько ответов модели люди передали владельцам проекта. */
  asked: number;
}

export interface ProjectModels {
  /** Модель, которая отвечает в проекте сейчас. */
  current: string;
  default: string;
  /** Проект выбирал модель, которой в каталоге больше нет: её идентификатор. */
  lost: string | null;
  models: ModelChoice[];
}

/** Итог проверки: умеет ли модель вызывать инструменты. */
export interface ModelCheck {
  ok: boolean;
  seconds: number;
  problem: string | null;
}

export async function fetchProjectModels(projectId: number): Promise<ProjectModels> {
  return (await jsonOrThrow(await request(`/api/projects/${projectId}/models`))) as ProjectModels;
}

export async function chooseModel(projectId: number, model: string): Promise<ProjectInfo> {
  return (await jsonOrThrow(await request(`/api/projects/${projectId}/model`, json("PUT", { model })))) as ProjectInfo;
}

export async function checkModel(projectId: number, model: string): Promise<ModelCheck> {
  return (await jsonOrThrow(
    await request(`/api/projects/${projectId}/model/check`, json("POST", { model })),
  )) as ModelCheck;
}
