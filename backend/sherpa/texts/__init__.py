"""Тексты, которые сервер показывает пользователю, на языках интерфейса.

Ошибки загрузки и разбора файлов собираются из данных, которых у интерфейса нет: номер строки,
имя файла. Поэтому сообщения сервера переводит сервер. Каталог языка — файл JSON рядом:
ключ → строка с местами для подстановки в фигурных скобках. Новый язык — новый файл.

Код не знает языка запроса там, где рождается сообщение (разбор файла, шаг агента). Он создаёт
Text — ключ и значения, — а строкой Text становится на выходе из сервера: в ответе с ошибкой
и в потоке событий, где язык запроса уже известен (api.errors, api.sse).

Числа в сообщениях стоят так, чтобы слово рядом не зависело от числа: «терминов: 12», а не
«12 терминов». Правил множественного числа, которые у каждого языка свои, сервер не знает.
"""
import json
from pathlib import Path

DEFAULT = "ru"

CATALOGS: dict[str, dict[str, str]] = {
    path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted(Path(__file__).parent.glob("*.json"))
}
LANGUAGES = tuple(CATALOGS)


class Text:
    """Сообщение пользователю: ключ каталога и значения для подстановки. Значением может быть другой Text."""

    def __init__(self, key: str, **params):
        if key not in CATALOGS[DEFAULT]:
            raise KeyError(key)  # опечатка в ключе видна сразу, а не когда сообщение понадобится
        self.key = key
        self.params = params

    def render(self, language: str = DEFAULT) -> str:
        catalog = CATALOGS.get(language, CATALOGS[DEFAULT])
        template = catalog.get(self.key) or CATALOGS[DEFAULT][self.key]
        return template.format(**{name: render(value, language) for name, value in self.params.items()})

    def __str__(self) -> str:
        return self.render()

    def __repr__(self) -> str:
        return f"Text({self.key!r}, {self.params!r})"

    def __eq__(self, other) -> bool:
        return isinstance(other, Text) and (self.key, self.params) == (other.key, other.params)

    def __hash__(self) -> int:
        return hash(self.key)


class Joined:
    """Перечень сообщений через разделитель: каждое переводится отдельно."""

    def __init__(self, items: list, separator: str = "; "):
        self.items = list(items)
        self.separator = separator

    def render(self, language: str = DEFAULT) -> str:
        return self.separator.join(render(item, language) for item in self.items)

    def __str__(self) -> str:
        return self.render()


def render(value, language: str = DEFAULT) -> str:
    """Значение как строка на языке language: Text и Joined переводятся, остальное пишется как есть."""
    return value.render(language) if isinstance(value, (Text, Joined)) else str(value)


def pick(accept_language: str | None) -> str:
    """Язык ответа по заголовку Accept-Language: первый из названных, который есть в каталоге."""
    wanted = []
    for part in (accept_language or "").split(","):
        tag, _, quality = part.strip().partition(";q=")
        try:
            weight = float(quality) if quality else 1.0
        except ValueError:
            weight = 0.0
        if tag and weight > 0:  # q=0 — «этот язык не нужен»
            wanted.append((weight, tag.lower().split("-")[0]))
    # Сортировка устойчива: при равном весе порядок заголовка сохраняется
    for _, code in sorted(wanted, key=lambda item: -item[0]):
        if code in CATALOGS:
            return code
    return DEFAULT
