"""Тесты приёма файлов при загрузке документов. База и модели не нужны."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, UploadFile

from sherpa import config
from sherpa.api.documents import save_uploads


def upload(name: str, data: bytes = b"1. text") -> UploadFile:
    return UploadFile(io.BytesIO(data), filename=name)


class TestSaveUploads(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.folder = Path(self.dir.name)

    def test_keeps_documents_and_reads_registry(self):
        docs, registry = save_uploads(
            [upload("b.md"), upload(".DS_Store"), upload("photo.png"),
             upload("Registry.CSV", "\ufefffile,title\nb.md,Б\n".encode()), upload("папка/a.txt")],
            self.folder,
        )
        self.assertEqual([name for name, _ in docs], ["a.txt", "b.md"])
        self.assertTrue(all(path.is_file() for _, path in docs))
        self.assertEqual(registry, "file,title\nb.md,Б\n")

    def test_same_names_do_not_overwrite(self):
        docs, _ = save_uploads([upload("x/a.md", b"one"), upload("y/a.md", b"two")], self.folder)
        self.assertEqual(sorted(path.read_bytes() for _, path in docs), [b"one", b"two"])

    def test_path_in_name_cannot_escape_folder(self):
        docs, _ = save_uploads([upload("../../evil.md")], self.folder)
        self.assertTrue(docs[0][1].resolve().is_relative_to(self.folder.resolve()))

    def test_registry_must_be_utf8(self):
        with self.assertRaises(HTTPException) as ctx:
            save_uploads([upload("registry.csv", "файл".encode("cp1251"))], self.folder)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_size_limit(self):
        with patch.object(config, "MAX_UPLOAD_MB", 1):
            with self.assertRaises(HTTPException) as ctx:
                save_uploads([upload("big.txt", b"x" * (1024 * 1024 + 1))], self.folder)
        self.assertEqual(ctx.exception.status_code, 413)


if __name__ == "__main__":
    unittest.main()
