"""Что запускают живые тесты: модель эмбеддингов и одна или несколько моделей для ответов.

По умолчанию — файлы GGUF из папки models/ в корне репозитория, в том числе во вложенных папках:
модель можно положить так, как она скачана. Файл, в имени которого есть
bge, embed, e5 или nomic, — модель эмбеддингов; каждый остальной — модель для ответов, и каждая
проходит вопросы по очереди: так две модели сравниваются одним прогоном.

Переменные окружения:
    SHERPA_LIVE=1               включает живые тесты
    SHERPA_LIVE_SETS            наборы вопросов через запятую — имена файлов из examples/questions без .toml;
                                all — все. По умолчанию — только corpus-en: маленький учебный пример
    SHERPA_LIVE_MODELS          папка с файлами GGUF (по умолчанию models/ в корне)
    SHERPA_LIVE_CHAT_GGUF       файлы моделей для ответов через запятую — вместо поиска в папке
    SHERPA_LIVE_EMBED_GGUF      файл модели эмбеддингов — вместо поиска в папке
    SHERPA_LIVE_LLM_URL, SHERPA_LIVE_LLM_MODEL       уже работающий сервер с моделью для ответов
    SHERPA_LIVE_EMBED_URL, SHERPA_LIVE_EMBED_MODEL   уже работающий сервер эмбеддингов
    SHERPA_LIVE_KEY             ключ для работающих серверов, если нужен
    SHERPA_LIVE_CONTEXT         размер контекста модели для ответов, токенов (16384)
    SHERPA_LIVE_MIN_SCORE       какая доля проверок качества должна пройти (0.7)
    LLAMA_SERVER                путь к llama-server, если его нет в PATH
"""
import os
import re
from dataclasses import dataclass
from pathlib import Path

from sherpa import config

EMBEDDING_NAME = re.compile(r"bge|embed|e5|nomic", re.IGNORECASE)
# Файлы, которые лежат рядом с моделями, но моделями для ответов не являются
NOT_A_CHAT_MODEL = re.compile(r"mmproj|rerank", re.IGNORECASE)


@dataclass(frozen=True)
class Target:
    """Модель для прогона: либо файл GGUF, который нужно запустить, либо адрес работающего сервера."""
    name: str
    gguf: Path | None = None
    url: str | None = None


@dataclass(frozen=True)
class Plan:
    embed: Target
    chats: list[Target]
    context: int
    min_score: float
    key: str


class NotConfigured(Exception):
    """Запускать нечего; текст говорит, чего не хватает."""


def enabled() -> bool:
    return os.environ.get("SHERPA_LIVE", "").strip().lower() in {"1", "true", "yes", "on"}


# Набор по умолчанию — маленький учебный пример: прогон занимает пару минут и не нагружает машину надолго
DEFAULT_SETS = ("corpus-en",)


def question_sets(available: list[str], env=os.environ) -> list[str]:
    """Какие наборы вопросов прогонять — из тех, что есть в examples/questions."""
    asked = [name.strip() for name in (env.get("SHERPA_LIVE_SETS") or "").split(",") if name.strip()]
    if "all" in asked:
        return list(available)
    wanted = asked or list(DEFAULT_SETS)
    unknown = [name for name in wanted if name not in available]
    if unknown:
        raise NotConfigured(f"нет набора вопросов {', '.join(unknown)}; есть: {', '.join(available)}")
    return wanted


def folder(env=os.environ) -> Path:
    return Path(env.get("SHERPA_LIVE_MODELS") or config.ROOT / "models").expanduser()


def model_name(path: Path) -> str:
    return path.name.removesuffix(".gguf")


def plan(env=os.environ) -> Plan:
    where = folder(env)
    files = sorted(where.rglob("*.gguf")) if where.is_dir() else []

    if env.get("SHERPA_LIVE_EMBED_URL"):
        embed = Target(env.get("SHERPA_LIVE_EMBED_MODEL") or "bge-m3", url=env["SHERPA_LIVE_EMBED_URL"])
    else:
        named = env.get("SHERPA_LIVE_EMBED_GGUF")
        found = [Path(named).expanduser()] if named else [f for f in files if EMBEDDING_NAME.search(f.name)]
        if not found:
            raise NotConfigured(f"нет модели эмбеддингов: положите файл GGUF (например, bge-m3) в {where} "
                                "или задайте SHERPA_LIVE_EMBED_URL")
        embed = Target(model_name(found[0]), gguf=found[0])

    if env.get("SHERPA_LIVE_LLM_URL"):
        if not env.get("SHERPA_LIVE_LLM_MODEL"):
            raise NotConfigured("задан SHERPA_LIVE_LLM_URL, но не задано имя модели SHERPA_LIVE_LLM_MODEL")
        chats = [Target(env["SHERPA_LIVE_LLM_MODEL"], url=env["SHERPA_LIVE_LLM_URL"])]
    else:
        named = env.get("SHERPA_LIVE_CHAT_GGUF")
        found = ([Path(part.strip()).expanduser() for part in named.split(",") if part.strip()] if named else
                 [f for f in files if not EMBEDDING_NAME.search(f.name) and not NOT_A_CHAT_MODEL.search(f.name)])
        if not found:
            raise NotConfigured(f"нет модели для ответов: положите файл GGUF в {where} или задайте SHERPA_LIVE_LLM_URL")
        chats = [Target(model_name(f), gguf=f) for f in found]

    missing = [str(t.gguf) for t in [embed, *chats] if t.gguf is not None and not t.gguf.is_file()]
    if missing:
        raise NotConfigured("нет файла: " + ", ".join(missing))
    return Plan(embed=embed, chats=chats, context=int(env.get("SHERPA_LIVE_CONTEXT") or 16384),
                min_score=float(env.get("SHERPA_LIVE_MIN_SCORE") or 0.7), key=env.get("SHERPA_LIVE_KEY") or "none")
