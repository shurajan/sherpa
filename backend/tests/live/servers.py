"""Запуск llama-server (llama.cpp) под файл GGUF и остановка после прогона.

llama-server выбран потому, что он открытый, ставится одной командой и отдаёт OpenAI-совместимый
адрес — тот же, по которому Sherpa обращается к любой модели. Ollama и LM Studio для тестов
не нужны, но их работающий сервер можно указать адресом (см. settings).
"""
import os
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from sherpa import config

from .settings import Target

LOGS = config.ROOT / ".live"
# Сколько секунд ждать загрузки модели в память
START_TIMEOUT = 600
# Модель эмбеддингов получает фрагмент целиком за один проход: пачка должна вмещать самый длинный
EMBED_CONTEXT = 8192


class ServerProblem(Exception):
    pass


@dataclass
class Server:
    name: str
    url: str                       # адрес OpenAI-совместимого API, с /v1
    process: subprocess.Popen | None = None
    log: Path | None = None


def binary() -> str | None:
    return os.environ.get("LLAMA_SERVER") or shutil.which("llama-server")


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def command(server: str, gguf: Path, alias: str, port: int, context: int, embedding: bool) -> list[str]:
    """Строка запуска llama-server. Шаблоны Jinja нужны для вызова инструментов; число слоёв на GPU
    сервер выбирает сам."""
    args = [server, "--model", str(gguf), "--alias", alias, "--host", "127.0.0.1", "--port", str(port)]
    if embedding:
        size = str(EMBED_CONTEXT)
        return args + ["--embedding", "--ctx-size", size, "--batch-size", size, "--ubatch-size", size]
    return args + ["--jinja", "--ctx-size", str(context)]


def tail(path: Path, lines: int = 15) -> str:
    try:
        return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


def healthy(port: int) -> bool:
    """Готов ли сервер: пока модель грузится, /health отвечает 503."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as response:
            return response.status == 200
    except urllib.error.HTTPError as answer:
        answer.close()
        return False
    except (urllib.error.URLError, OSError):
        return False


def start(target: Target, context: int, embedding: bool = False) -> Server:
    """Поднимает сервер под файл модели и ждёт, пока модель загрузится. У цели с адресом запускать нечего."""
    if target.url:
        return Server(target.name, target.url.rstrip("/"))
    server = binary()
    if server is None:
        raise ServerProblem("не найден llama-server: установите llama.cpp (brew install llama.cpp) "
                            "или задайте путь в LLAMA_SERVER")
    LOGS.mkdir(exist_ok=True)
    log = LOGS / f"{target.name}.log"
    port = free_port()
    with log.open("w", encoding="utf-8") as out:
        process = subprocess.Popen(command(server, target.gguf, target.name, port, context, embedding),
                                   stdout=out, stderr=subprocess.STDOUT)
    started = time.monotonic()
    while time.monotonic() - started < START_TIMEOUT:
        if process.poll() is not None:
            raise ServerProblem(f"llama-server с моделью {target.name} завершился при запуске "
                                f"(код {process.returncode}). Конец журнала {log}:\n{tail(log)}")
        if healthy(port):
            return Server(target.name, f"http://127.0.0.1:{port}/v1", process, log)
        time.sleep(1)
    stop(Server(target.name, "", process, log))
    raise ServerProblem(f"модель {target.name} не загрузилась за {START_TIMEOUT} с. Журнал: {log}")


def stop(server: Server) -> None:
    """Останавливает сервер, который запустили тесты. Чужой сервер, заданный адресом, не трогает."""
    if server.process is None or server.process.poll() is not None:
        return
    server.process.terminate()
    try:
        server.process.wait(timeout=20)
    except subprocess.TimeoutExpired:
        server.process.kill()
        server.process.wait()


@contextmanager
def running(target: Target, context: int, embedding: bool = False):
    server = start(target, context, embedding)
    try:
        yield server
    finally:
        stop(server)
