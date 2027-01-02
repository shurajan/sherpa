"""Каталог пространств: поиск пространства по вопросу без модели и порядок по популярности.

Поиск идёт в двух местах сразу — по описаниям пространств и по фрагментам их документов — и по двум
признакам: по словам и по смыслу. Описание весит больше: оно говорит, о чём пространство по замыслу
владельцев. Документы страхуют от неполного описания, но одно упоминание пространство почти не поднимает:
считается, сколько его фрагментов попало в лучшие по всему каталогу.
"""
import math
from dataclasses import dataclass, field

from .. import config, llm
from ..storage import catalog as store
from ..storage.catalog import Scope
from ..storage.connection import to_pgvector

# Пространство с оценкой ниже этой в выдачу не попадает: одно случайное слово в одном пункте — не находка
MIN_SCORE = 0.01
# Столько пространств возвращает поиск
LIMIT = 20
# Сколько найденных пунктов документов показывается у пространства
REASON_CHUNKS = 2
SNIPPET = 200


def popularity(counts: list[int]) -> float:
    """Популярность пространства по числу вопросов каждого спрашивавшего.

    Человек приносит балл за первый вопрос и всё меньше за каждый следующий: значимы и число людей,
    и число вопросов, но один человек с сотней вопросов не обгоняет пространство, которым пользуется отдел.
    """
    return sum(1 + math.log(n) for n in counts if n > 0)


def usage(conn, space_ids: list[int]) -> dict[int, dict]:
    """Кто пользовался пространствами за последние дни: число людей, число вопросов и балл для порядка."""
    counts = store.question_counts(conn, space_ids, config.POPULARITY_DAYS) if space_ids else {}
    return {
        space_id: {"people": len(per_person), "questions": sum(per_person), "score": popularity(per_person)}
        for space_id, per_person in counts.items()
    }


# Сколько второй признак добавляет к лучшему: текст, подошедший и по словам, и по смыслу, стоит выше
SECOND_SIGNAL = 0.25


def strength(words: float, similarity: float | None) -> float:
    """Насколько текст подходит запросу, от 0 до 1. words — доля слов запроса, найденных в тексте;
    similarity — близость по смыслу, None — сравнить нечем. Считается лучший из двух признаков,
    второй его усиливает: 1 получает текст, подошедший полностью и по словам, и по смыслу."""
    floor = config.CATALOG_MIN_SIMILARITY
    meaning = 0.0 if similarity is None else min(max(0.0, (similarity - floor) / (1 - floor)), 1.0)
    words = min(max(float(words), 0.0), 1.0)
    return (max(words, meaning) + SECOND_SIGNAL * min(words, meaning)) / (1 + SECOND_SIGNAL)


@dataclass
class Found:
    space_id: int
    score: float
    about: float                 # насколько подошло описание
    documents: float             # насколько подошли документы
    snippet: str | None = None   # место в описании, где нашлись слова запроса
    parts: list[dict] = field(default_factory=list)   # оно же по частям {text, hit}: hit — слово запроса
    chunks: list[dict] = field(default_factory=list)   # лучшие найденные пункты документов


def embed_query(embed_client, query: str) -> str | None:
    """Вектор запроса. Сервис эмбеддингов недоступен — None: каталог ищет по словам."""
    if embed_client is None:
        return None
    try:
        return to_pgvector(llm.embed(embed_client, [query])[0])
    except Exception:
        return None


def search(conn, embed_client, scope: Scope, query: str, limit: int = LIMIT) -> list[Found]:
    """Пространства набора scope, подходящие запросу, лучшие первыми."""
    query = " ".join(query.split())
    if not query:
        return []
    vector = embed_query(embed_client, query)
    model = config.EMBED_MODEL
    about = {row["id"]: strength(row["words"], row["similarity"])
             for row in store.about_matches(conn, scope, query, vector, model)}

    # Лучшие фрагменты по всему каталогу; пространству засчитываются те, что попали в их число
    chunks = store.chunk_matches(conn, scope, query, vector, model, config.SEARCH_POOL)
    for chunk in chunks:
        chunk["strength"] = strength(chunk["words"], chunk["similarity"])
    best = sorted((c for c in chunks if c["strength"] > 0), key=lambda c: (-c["strength"], c["id"]))
    best = best[:config.CATALOG_CHUNKS]
    by_space: dict[int, list[dict]] = {}
    for chunk in best:
        by_space.setdefault(chunk["space_id"], []).append(chunk)

    weight = config.CATALOG_ABOUT_WEIGHT
    found = []
    for space_id in about.keys() | by_space.keys():
        own = by_space.get(space_id, [])
        documents = sum(c["strength"] for c in own) / config.CATALOG_CHUNKS
        score = weight * about.get(space_id, 0.0) + (1 - weight) * documents
        if score >= MIN_SCORE:
            found.append(Found(space_id, score, about.get(space_id, 0.0), documents, chunks=[
                {"title": c["title"], "doc_type": c["doc_type"], "path": c["path"],
                 "text": " ".join(c["text"].split())[:SNIPPET]}
                for c in own[:REASON_CHUNKS]
            ]))
    found.sort(key=lambda f: (-f.score, f.space_id))
    found = found[:limit]

    snippets = store.about_snippets(conn, [f.space_id for f in found if f.about > 0], query)
    for item in found:
        item.parts = snippets.get(item.space_id, [])
        item.snippet = "".join(part["text"] for part in item.parts) or None
    return found
