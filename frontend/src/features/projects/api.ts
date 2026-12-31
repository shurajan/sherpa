import { json, jsonOrThrow, request } from "../../api/http";

export interface ProjectInfo {
  id: number;
  name: string;
  created_at: string;
  embed_model: string;
  documents: number;
  chunks: number;
}

export async function fetchProjects(): Promise<ProjectInfo[]> {
  return (await jsonOrThrow(await request("/api/projects"))) as ProjectInfo[];
}

export async function createProject(name: string): Promise<ProjectInfo> {
  return (await jsonOrThrow(await request("/api/projects", json("POST", { name })))) as ProjectInfo;
}

export async function renameProject(id: number, name: string): Promise<ProjectInfo> {
  return (await jsonOrThrow(await request(`/api/projects/${id}`, json("PATCH", { name })))) as ProjectInfo;
}

export async function deleteProject(id: number): Promise<void> {
  await jsonOrThrow(await request(`/api/projects/${id}`, { method: "DELETE" }));
}
