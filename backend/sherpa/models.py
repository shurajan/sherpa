"""Каталог моделей: какие LLM доступны пространствам и как к каждой обращаться.

Каталог — файл models.toml в корне (путь меняет MODELS_FILE). Его ведёт тот, кто разворачивает Sherpa;
владельцы пространства выбирают из него модель пространства. Без файла каталог состоит из одной модели —
qwen3:14b на локальном Ollama или той, что задана переменными LLM_*.

Модель эмбеддингов в каталог не входит: векторы разных моделей несравнимы, и выбирать её нельзя.
"""
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, Mapping

from . import config, llm
from .errors import SpaceError

ID_MAX = 100
_FIELDS = {"id", "model", "title", "description", "base_url", "api_key_env", "params", "local"}


@dataclass(frozen=True)
class Model:
    id: str                 # идентификатор в каталоге: хранится у пространства и в журнале
    name: str               # имя модели на сервере
    title: str              # как модель называется в интерфейсе
    description: str = ""   # чем она известна: язык, тематика, скорость
    base_url: str = ""
    api_key: str = field(default="", repr=False)
    # Параметры запроса сверх обычных: temperature, max_tokens, extra_body — например, чтобы отключить размышления
    params: dict = field(default_factory=dict)
    # Как запустить модель локально: runner, load, context. Сервер это не читает — читают живые тесты
    local: dict = field(default_factory=dict)


class Bound:
    """Клиент, привязанный к модели каталога: подставляет в каждый запрос её имя и параметры.

    Повторяет ту часть клиента OpenAI, которой пользуется Sherpa, поэтому агент и советчик
    не знают, какая модель им досталась.
    """

    def __init__(self, client, model: Model):
        self.client, self.model = client, model
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        return self.client.chat.completions.create(**{**kwargs, **self.model.params, "model": self.model.name})

    def with_options(self, **options) -> "Bound":
        narrowed = getattr(self.client, "with_options", None)
        return Bound(narrowed(**options) if callable(narrowed) else self.client, self.model)


class Catalog:
    def __init__(self, models: list[Model], default: str, make_client: Callable[[Model], object] | None = None):
        self.models = {model.id: model for model in models}
        self.default = self.models[default]
        self._make_client = make_client or (lambda model: llm.chat_client(model.base_url, model.api_key))
        self._clients: dict[tuple[str, str], object] = {}

    def __iter__(self):
        return iter(self.models.values())

    def __len__(self) -> int:
        return len(self.models)

    def get(self, model_id: str | None) -> Model | None:
        return self.models.get(model_id) if model_id else None

    def resolve(self, model_id: str | None) -> Model:
        """Модель пространства. Пространство без выбора и пространство, чью модель из каталога убрали, получают модель по умолчанию."""
        return self.get(model_id) or self.default

    def lost(self, model_id: str | None) -> bool:
        """Пространство выбирало модель, которой в каталоге больше нет."""
        return bool(model_id) and model_id not in self.models

    def title(self, model_id: str | None) -> str | None:
        """Название для интерфейса. Модель, которой в каталоге нет, называется так, как записана в журнале."""
        known = self.get(model_id)
        return known.title if known else model_id

    def bound(self, model_id: str | None = None) -> Bound:
        """Клиент модели. Модели на одном сервере с одним ключом делят одно соединение."""
        model = self.resolve(model_id)
        key = (model.base_url, model.api_key)
        if key not in self._clients:
            self._clients[key] = self._make_client(model)
        return Bound(self._clients[key], model)


def single() -> Catalog:
    """Каталог из одной модели — когда файла каталога нет."""
    model = Model(id=config.LLM_MODEL, name=config.LLM_MODEL, title=config.LLM_MODEL,
                  base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY)
    return Catalog([model], model.id)


def _text(entry: dict, name: str, number: int, required: bool = False) -> str:
    value = entry.get(name, "")
    if not isinstance(value, str):
        raise SpaceError("models.bad_field", number=number, field=name)
    value = value.strip()
    if required and not value:
        raise SpaceError("models.no_field", number=number, field=name)
    return value


def _table(entry: dict, name: str, number: int) -> dict:
    value = entry.get(name, {})
    if not isinstance(value, dict):
        raise SpaceError("models.bad_field", number=number, field=name)
    return value


def read(text: str, env: Mapping[str, str] | None = None) -> Catalog:
    """Разбирает models.toml. Ошибка в каталоге останавливает запуск: с половиной моделей сервер не поднимается."""
    env = os.environ if env is None else env
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise SpaceError("models.bad_file", error=str(e))
    entries = data.get("models")
    if not isinstance(entries, list) or not entries:
        raise SpaceError("models.empty")
    models: list[Model] = []
    for number, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise SpaceError("models.bad_field", number=number, field="models")
        unknown = sorted(set(entry) - _FIELDS)
        if unknown:
            raise SpaceError("models.unknown_field", number=number, field=unknown[0])
        model_id = _text(entry, "id", number, required=True)
        if len(model_id) > ID_MAX:
            raise SpaceError("models.bad_field", number=number, field="id")
        if any(model.id == model_id for model in models):
            raise SpaceError("models.duplicate", id=model_id)
        base_url = _text(entry, "base_url", number) or config.LLM_BASE_URL
        key_env = _text(entry, "api_key_env", number)
        if key_env:
            api_key = env.get(key_env, "")
            if not api_key:
                raise SpaceError("models.no_key", id=model_id, env=key_env)
        else:
            # Ключ не назван: модель живёт там же, где основная, либо серверу ключ не нужен (локальный)
            api_key = config.LLM_API_KEY if base_url == config.LLM_BASE_URL else "none"
        name = _text(entry, "model", number, required=True)
        models.append(Model(
            id=model_id, name=name, title=_text(entry, "title", number) or name,
            description=_text(entry, "description", number), base_url=base_url, api_key=api_key,
            params=_table(entry, "params", number), local=_table(entry, "local", number),
        ))
    default = data.get("default", models[0].id)
    if not isinstance(default, str) or not any(model.id == default for model in models):
        raise SpaceError("models.unknown_default", id=str(default))
    return Catalog(models, default)


def load(path: Path | None = None) -> Catalog:
    path = path or config.MODELS_FILE
    if not path.exists():
        return single()
    return read(path.read_text(encoding="utf-8"))
