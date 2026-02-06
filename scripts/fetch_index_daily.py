import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import os
from datetime import datetime
import pandas as pd
import tushare as ts

from config import DEFAULT_START, DEFAULT_END, INDEX_CODES
from src.env import load_env
from src.db import get_conn, init_db, upsert_by_date_and_code


def _today_yyyymmdd():
    return datetime.now().strftime("%Y%m%d")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", default=DEFAULT_START)
    parser.add_argument("--end", default=DEFAULT_END)
    args = parser.parse_args()

    start_date = args.start or DEFAULT_START
    end_date = args.end or _today_yyyymmdd()

    load_env()
    token = os.getenv("TUSHARE_TOKEN")
    if not token or token == "YOUR_TOKEN":
        raise SystemExit("TUSHARE_TOKEN not set. Fill it in .env")

    ts.set_token(token)
    pro = ts.pro_api()

    conn = get_conn()
    init_db(conn)

    index_frames = []
    for code in INDEX_CODES:
        try:
            idx = pro.index_daily(ts_code=code, start_date=start_date, end_date=end_date)
        except Exception:
            idx = None
        if idx is not None and not idx.empty:
            idx = idx[["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount", "pct_chg"]]
            index_frames.append(idx)

    if index_frames:
        index_all = pd.concat(index_frames, ignore_index=True)
        upsert_by_date_and_code(conn, "index_daily", index_all, "trade_date", "ts_code")
        print("index_daily refreshed.")
    else:
        print("index_daily skipped (no permission or empty result).")

    conn.close()


if __name__ == "__main__":
    main()
