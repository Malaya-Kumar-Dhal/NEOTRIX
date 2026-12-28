import os
from pathlib import Path

DATA_DIR = Path(os.getenv("AION_DATA_DIR", Path.home() / ".aion"))
DB_PATH = Path(os.getenv("AION_DB_PATH", DATA_DIR / "aion.sqlite3"))
MAX_UPLOAD_BYTES = int(os.getenv("AION_MAX_UPLOAD_BYTES", str(20 * 1024 * 1024)))
