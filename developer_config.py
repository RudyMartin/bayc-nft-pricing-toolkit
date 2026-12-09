"""Load optional, non-secret settings shared by the chat and experiments."""
import os
from pathlib import Path

SETTINGS = frozenset({"OPENROUTER_MODEL", "LOCAL_MODEL", "LOCAL_LLM_BASE_URL"})


def load_settings(path=None):
    """Read .env or an explicit file. Process environment values take precedence."""
    file = Path(".env") if path is None else Path(path)
    values = {}
    try:
        lines = file.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        if path is not None:
            raise
        lines = []
    for number, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, value = stripped.partition("=")
        key = key.strip()
        if not separator or key not in SETTINGS:
            raise ValueError(f"{file}:{number}: expected a supported non-secret setting")
        value = value.strip()
        if value[:1] in {"'", '"'}:
            if len(value) < 2 or value[-1] != value[0]:
                raise ValueError(f"{file}:{number}: unmatched quote")
            value = value[1:-1]
        if value:
            values[key] = value
    values.update({key: os.environ[key] for key in SETTINGS if os.environ.get(key)})
    return values
