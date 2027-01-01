/** Короткое имя модели для тесных мест: без поставщика перед косой чертой. Полное имя — в подсказке. */
export function shortModel(model: string): string {
  return model.slice(model.lastIndexOf("/") + 1);
}
