import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from config import load_settings


class DeveloperConfigChecks(unittest.TestCase):
    def test_explicit_file_overrides_defaults_and_ignores_shell(self):
        with TemporaryDirectory() as directory, patch.dict(
            os.environ, {"LOCAL_MODEL": "shell-model"}, clear=True
        ):
            path = Path(directory) / ".env"
            path.write_text('# Local settings\nLOCAL_MODEL="file-model"\n'
                            'OPENROUTER_MODEL=qwen/qwen3.6-35b-a3b\n', encoding="utf-8")
            self.assertEqual(load_settings(path), {
                "LOCAL_MODEL": "file-model", "OPENROUTER_MODEL": "qwen/qwen3.6-35b-a3b",
                "LOCAL_LLM_BASE_URL": "http://127.0.0.1:8080/v1"
            })
            self.assertIsNone(load_settings()["LOCAL_MODEL"])
            self.assertNotIn("OPENROUTER_MODEL", os.environ)

    def test_rejects_credentials_without_echoing_them(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("OPENROUTER_API_KEY=fixture-secret\n", encoding="utf-8")
            with self.assertRaises(ValueError) as raised:
                load_settings(path)
            self.assertNotIn("fixture-secret", str(raised.exception))

    def test_explicit_missing_file_is_an_error(self):
        with TemporaryDirectory() as directory:
            with self.assertRaises(FileNotFoundError):
                load_settings(Path(directory) / "missing.env")


if __name__ == "__main__":
    unittest.main()
