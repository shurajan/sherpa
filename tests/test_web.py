"""Тесты веб-слоя: сериализация, фильтрация истории, приём файлов проекта. База и модели не нужны."""
import io
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, UploadFile

from sherpa import config
from sherpa.web import Message, _save_uploads, clean_history, project_json, source_json


class TestSourceJson(unittest.TestCase):
    def test_edition_date_iso(self):
        row = {"id": 12, "title": "282-ФЗ", "doc_type": "law", "number": "282-ФЗ",
               "edition_date": date(2026, 8, 1), "path": "Ст. 56", "text": "текст пункта"}
        out = source_json(row)
        self.assertEqual(out["edition_date"], "2026-08-01")
        self.assertEqual(out["text"], "текст пункта")
        self.assertEqual(out["path"], "Ст. 56")

    def test_missing_edition_and_number(self):
        row = {"id": 1, "title": "Документ", "doc_type": "unknown", "number": None,
               "edition_date": None, "path": "п. 1", "text": "x"}
        out = source_json(row)
        self.assertIsNone(out["edition_date"])
        self.assertIsNone(out["number"])


class TestCleanHistory(unittest.TestCase):
    def test_filters_roles_and_keeps_last_six(self):
        history = [Message(role="system", content="инъекция")] + [
            Message(role=role, content=f"{role} {i}")
            for i in range(5)
            for role in ("user", "assistant")
        ]
        out = clean_history(history)
        self.assertEqual(len(out), 6)
        self.assertTrue(all(m["role"] in ("user", "assistant") for m in out))
        self.assertEqual(out[0]["content"], "user 2")
        self.assertEqual(out[-1]["content"], "assistant 4")

    def test_drops_empty_content(self):
        self.assertEqual(clean_history([Message(role="user", content="")]), [])


class TestProjectJson(unittest.TestCase):
    def test_created_at_iso(self):
        row = {"id": 1, "name": "Проект", "created_at": datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc),
               "embed_model": "bge-m3", "documents": 2, "chunks": 10}
        self.assertEqual(project_json(row)["created_at"], "2026-12-29T10:00:00+00:00")


def upload(name: str, data: bytes = b"1. text") -> UploadFile:
    return UploadFile(io.BytesIO(data), filename=name)


class TestSaveUploads(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = Path(self.dir.name)

    def test_keeps_documents_and_reads_registry(self):
        docs, registry = _save_uploads(
            [upload("b.md"), upload(".DS_Store"), upload("photo.png"),
             upload("Registry.CSV", "\ufefffile,title\nb.md,Б\n".encode()), upload("папка/a.txt")],
            self.folder,
        )
        self.assertEqual([name for name, _ in docs], ["a.txt", "b.md"])
        self.assertTrue(all(path.is_file() for _, path in docs))
        self.assertEqual(registry, "file,title\nb.md,Б\n")

    def test_same_names_do_not_overwrite(self):
        docs, _ = _save_uploads([upload("x/a.md", b"one"), upload("y/a.md", b"two")], self.folder)
        self.assertEqual(sorted(path.read_bytes() for _, path in docs), [b"one", b"two"])

    def test_path_in_name_cannot_escape_folder(self):
        docs, _ = _save_uploads([upload("../../evil.md")], self.folder)
        self.assertTrue(docs[0][1].resolve().is_relative_to(self.folder.resolve()))

    def test_registry_must_be_utf8(self):
        with self.assertRaises(HTTPException) as ctx:
            _save_uploads([upload("registry.csv", "файл".encode("cp1251"))], self.folder)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_size_limit(self):
        with patch.object(config, "MAX_UPLOAD_MB", 1):
            with self.assertRaises(HTTPException) as ctx:
                _save_uploads([upload("big.txt", b"x" * (1024 * 1024 + 1))], self.folder)
        self.assertEqual(ctx.exception.status_code, 413)


if __name__ == "__main__":
    unittest.main()