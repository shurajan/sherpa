"""Ошибки, текст которых показывается пользователю на языке интерфейса."""
from .texts import Text


class SpaceError(Exception):
    """Ошибка, которую исправляет пользователь: название пространства, реестр, файл словаря, несовместимая модель.

    Создаётся из ключа каталога сообщений и значений для подстановки или из готового Text.
    str(ошибка) — текст на языке по умолчанию; на языке запроса его пишет веб-слой.
    """

    def __init__(self, text: Text | str, **params):
        self.text = text if isinstance(text, Text) else Text(text, **params)
        super().__init__(str(self.text))
