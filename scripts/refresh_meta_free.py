import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import akshare as ak
import time


def _fetch_basic_list(max_retries=5, sleep_seconds=2):
    last_exc = None
    for _ in range(max_retries):
        try:
            return ak.stock_info_a_code_name()
        except Exception as exc:
            last_exc = exc
            time.sleep(sleep_seconds)
    raise last_exc


def _fetch_spot(max_retries=5, sleep_seconds=2):
    last_exc = None
    for _ in range(max_retries):
        try:
            return ak.stock_zh_a_spot_em()
        except Exception as exc:
            last_exc = exc
            time.sleep(sleep_seconds)
    raise last_exc


from src.db import get_conn, init_db


def _is_a_share(code):
    code = str(code).zfill(6)
    return code.startswith(("000", "001", "002", "300", "301", "600", "601", "603", "605", "688"))


def main():
    try:
        df = _fetch_spot()
        if df is None or df.empty:
            raise ValueError("stock_zh_a_spot_em returned empty")

        # Fix column references - use actual column names
        if "代码" in df.columns and "名称" in df.columns:
            df = df[df["代码"].apply(_is_a_share)].copy()
            df["ts_code"] = df["代码"].astype(str).str.zfill(6)
            df["name"] = df["名称"].astype(str)
        else:
            # If column names are different, try to get them from basic list
            basic = _fetch_basic_list()
            if basic is None or basic.empty:
                raise SystemExit("stock_info_a_code_name returned empty")
            basic["ts_code"] = basic["code"].astype(str).str.zfill(6)
            basic["name"] = basic["name"].astype(str)
            df = basic[["ts_code", "name"]].copy()
    except Exception:
        basic = _fetch_basic_list()
        if basic is None or basic.empty:
            raise SystemExit("stock_info_a_code_name returned empty")
        basic["ts_code"] = basic["code"].astype(str).str.zfill(6)
        basic["name"] = basic["name"].astype(str)
        df = basic[["ts_code", "name"]].copy()

    # Attempt to get industry information from AkShare
    try:
        # Try to get detailed stock info that might include industry
        stock_info = ak.stock_info_a_code_name()
        if not stock_info.empty:
            # Merge with existing data to get industry information
            df = df.merge(stock_info[['code', 'industry']], left_on='ts_code', right_on='code', how='left')
            df['industry'] = df['industry'].fillna('').str.strip()
            df = df.drop('code', axis=1)
        else:
            df['industry'] = ''
    except Exception as e:
        print(f"Warning: Could not fetch detailed stock info for industry: {e}")
        df['industry'] = ''

    df["list_date"] = ""
    df["is_st"] = df["name"].str.contains("ST", case=False, na=False).astype(int)

    out = df[["ts_code", "name", "industry", "list_date", "is_st"]]

    conn = get_conn()
    init_db(conn)
    conn.execute("DELETE FROM meta_stock")
    conn.commit()
    out.to_sql("meta_stock", conn, if_exists="append", index=False)
    conn.close()

    print(f"meta_stock refreshed: {len(out)} rows")


if __name__ == "__main__":
    main()