"""Load optional, non-secret settings shared by the chat and experiments."""
import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

OPENROUTER_MODEL = "qwen/qwen3.6-35b-a3b"
LOCAL_MODEL = None  # Set to the exact model ID advertised by your local server.
LOCAL_LLM_BASE_URL = "http://127.0.0.1:8080/v1"

CREDENTIAL_NAMES = ("OPENROUTER_API_KEY", "OPENSEA_API_KEY", "LOCAL_LLM_API_KEY")
SETTINGS = ("OPENROUTER_MODEL", "LOCAL_MODEL", "LOCAL_LLM_BASE_URL")


def load_settings(path=None):
    """Read .env or an explicit file. Process environment values take precedence."""
    file = Path(".env") if path is None else Path(path)
    values = {key: globals()[key] for key in SETTINGS}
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



def main():
    parser = argparse.ArgumentParser(description="Show startup model settings and credential names.")
    parser.add_argument("--env-file", type=Path)
    args = parser.parse_args()
    try:
        values = load_settings(args.env_file)
        endpoint = urlsplit(values["LOCAL_LLM_BASE_URL"])
        if endpoint.username is not None or endpoint.password is not None or endpoint.query or endpoint.fragment:
            raise ValueError("LOCAL_LLM_BASE_URL must not contain credentials, a query, or a fragment")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({"settings": values, "credentials_resolved_by_swarm_auth": CREDENTIAL_NAMES}, indent=2))


if __name__ == "__main__":
    main()
