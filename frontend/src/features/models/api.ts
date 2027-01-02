import { json, jsonOrThrow, request } from "../../api/http";
import type { SpaceInfo } from "../spaces/api";

/** Модель каталога глазами пространства: что это за модель и сколько её ответов в этом пространстве люди передали владельцам. */
export interface ModelChoice {
  id: string;
  title: string;
  description: string;
  answers: number;
  /** Сколько ответов модели люди передали владельцам пространства. */
  asked: number;
}

export interface SpaceModels {
  /** Модель, которая отвечает в пространстве сейчас. */
  current: string;
  default: string;
  /** Пространство выбирало модель, которой в каталоге больше нет: её идентификатор. */
  lost: string | null;
  models: ModelChoice[];
}

/** Итог проверки: умеет ли модель вызывать инструменты. */
export interface ModelCheck {
  ok: boolean;
  seconds: number;
  problem: string | null;
}

export async function fetchSpaceModels(spaceId: number): Promise<SpaceModels> {
  return (await jsonOrThrow(await request(`/api/spaces/${spaceId}/models`))) as SpaceModels;
}

export async function chooseModel(spaceId: number, model: string): Promise<SpaceInfo> {
  return (await jsonOrThrow(await request(`/api/spaces/${spaceId}/model`, json("PUT", { model })))) as SpaceInfo;
}

export async function checkModel(spaceId: number, model: string): Promise<ModelCheck> {
  return (await jsonOrThrow(
    await request(`/api/spaces/${spaceId}/model/check`, json("POST", { model })),
  )) as ModelCheck;
}
