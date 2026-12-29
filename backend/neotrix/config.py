import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_project_env() -> None:
    """Load project .env before application settings, with file values taking precedence.

    A stale Windows user or machine variable must not shadow the credential the
    developer placed beside this checkout. Values are never logged or returned.
    """
    env_path = PROJECT_ROOT / ".env"
    try:
        lines = env_path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for line in lines:
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        if value.startswith("export "):
            value = value[7:].lstrip()
        name, separator, content = value.partition("=")
        name = name.strip()
        if not separator or not name or not (name[0].isalpha() or name[0] == "_"):
            continue
        if not all(char.isalnum() or char == "_" for char in name):
            continue
        content = content.strip()
        if len(content) >= 2 and content[0] == content[-1] and content[0] in "\"'":
            content = content[1:-1]
        elif " #" in content:
            content = content.split(" #", 1)[0].rstrip()
        os.environ[name] = content


_load_project_env()

DATA_DIR = Path(os.getenv("NEOTRIX_DATA_DIR", Path.home() / ".neotrix"))
DB_PATH = Path(os.getenv("NEOTRIX_DB_PATH", DATA_DIR / "neotrix.sqlite3"))
MAX_UPLOAD_BYTES = int(os.getenv("NEOTRIX_MAX_UPLOAD_BYTES", str(20 * 1024 * 1024)))
