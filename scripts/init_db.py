import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.db import get_conn, init_db


def main():
    conn = get_conn()
    init_db(conn)
    conn.close()
    print("SQLite schema initialized.")


if __name__ == "__main__":
    main()
