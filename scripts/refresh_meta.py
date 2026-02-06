import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import os
import time
import tushare as ts

from src.env import load_env
from src.db import get_conn, init_db


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sleep", type=int, default=0, help="Sleep seconds before fetching (optional)")
    args = parser.parse_args()

    if args.sleep:
        time.sleep(args.sleep)

    load_env()
    token = os.getenv("TUSHARE_TOKEN")
    if not token or token == "YOUR_TOKEN":
        raise SystemExit("TUSHARE_TOKEN not set. Fill it in .env")

    ts.set_token(token)
    pro = ts.pro_api()

    conn = get_conn()
    init_db(conn)

    try:
        stock_basic = pro.stock_basic(
            exchange="",
            list_status="L",
            fields="ts_code,name,industry,list_date",
        )
    except Exception as exc:
        raise SystemExit(f"stock_basic fetch failed: {exc}")

    stock_basic["is_st"] = stock_basic["name"].str.contains("ST", case=False, na=False).astype(int)
    conn.execute("DELETE FROM meta_stock")
    conn.commit()
    stock_basic.to_sql("meta_stock", conn, if_exists="append", index=False)
    conn.close()

    print("meta_stock refreshed.")


if __name__ == "__main__":
    main()
