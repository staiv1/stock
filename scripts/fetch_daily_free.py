import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import argparse
import time
import pandas as pd
import akshare as ak

from src.db import get_conn, init_db


def _is_a_share(code):
    code = str(code).zfill(6)
    return code.startswith(("000", "001", "002", "300", "301", "600", "601", "603", "605", "688"))


def _fetch_spot(max_retries=5, sleep_seconds=2):
    last_exc = None
    for _ in range(max_retries):
        try:
            return ak.stock_zh_a_spot_em()
        except Exception as exc:
            last_exc = exc
            time.sleep(sleep_seconds)
    raise last_exc


def _fetch_basic_list(max_retries=5, sleep_seconds=2):
    last_exc = None
    for _ in range(max_retries):
        try:
            return ak.stock_info_a_code_name()
        except Exception as exc:
            last_exc = exc
            time.sleep(sleep_seconds)
    raise last_exc


def _normalize_daily(df, code):
    if df is None or df.empty:
        return pd.DataFrame()

    df = df.rename(
        columns={
            "日期": "trade_date",
            "开盘": "open",
            "最高": "high",
            "最低": "low",
            "收盘": "close",
            "成交量": "vol",
            "成交额": "amount",
            "涨跌幅": "pct_chg",
        }
    )

    keep = ["trade_date", "open", "high", "low", "close", "vol", "amount", "pct_chg"]
    df = df[keep].copy()
    df["trade_date"] = pd.to_datetime(df["trade_date"], errors="coerce").dt.strftime("%Y%m%d")
    df = df.dropna(subset=["trade_date"]).copy()
    df["ts_code"] = str(code).zfill(6)

    return df[["ts_code"] + keep]


def _fetch_hist(symbol, start_date, end_date, adjust, timeout, max_retries=3, sleep_seconds=1):
    for _ in range(max_retries):
        try:
            return ak.stock_zh_a_hist(
                symbol=symbol,
                period="daily",
                start_date=start_date,
                end_date=end_date,
                adjust="" if adjust == "none" else adjust,
                timeout=timeout,
            )
        except Exception:
            time.sleep(sleep_seconds)
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True, help="YYYYMMDD")
    parser.add_argument("--end", default=None, help="YYYYMMDD")
    parser.add_argument("--limit", type=int, default=300, help="limit number of stocks")
    parser.add_argument("--sleep", type=float, default=0.2)
    parser.add_argument("--adjust", default="qfq", choices=["qfq", "hfq", "none"])
    parser.add_argument("--timeout", type=float, default=10.0)
    args = parser.parse_args()

    try:
        df = _fetch_spot()
    except Exception:
        df = None

    if df is None or df.empty:
        basic = _fetch_basic_list()
        if basic is None or basic.empty:
            raise SystemExit("stock_info_a_code_name returned empty")
        basic = basic[basic["code"].apply(_is_a_share)].copy()
        if args.limit:
            basic = basic.head(args.limit)
        codes = basic["code"].astype(str).str.zfill(6).tolist()
    else:
        df = df[df["代码"].apply(_is_a_share)].copy()
        if "成交额" in df.columns:
            df = df.sort_values("成交额", ascending=False)
        if args.limit:
            df = df.head(args.limit)
        codes = df["代码"].astype(str).str.zfill(6).tolist()

    conn = get_conn()
    init_db(conn)

    try:
        for idx, code in enumerate(codes, 1):
            hist = _fetch_hist(
                symbol=code,
                start_date=args.start,
                end_date=args.end,
                adjust=args.adjust,
                timeout=args.timeout,
            )

            norm = _normalize_daily(hist, code)
            if norm.empty:
                continue

            conn.execute(
                "DELETE FROM daily_bar WHERE ts_code = ? AND trade_date >= ? AND trade_date <= ?",
                (str(code).zfill(6), args.start, args.end or "99999999"),
            )
            conn.commit()
            norm.to_sql("daily_bar", conn, if_exists="append", index=False)

            if args.sleep:
                time.sleep(args.sleep)

            if idx % 50 == 0:
                print(f"progress: {idx}/{len(codes)}")
    finally:
        conn.close()

    print("free daily fetch completed")


if __name__ == "__main__":
    main()
