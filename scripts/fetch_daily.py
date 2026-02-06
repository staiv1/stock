import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import os
from datetime import datetime, timedelta
import pandas as pd
import tushare as ts
import time

from config import DEFAULT_START, DEFAULT_END, INDEX_CODES
from src.env import load_env
from src.db import get_conn, init_db, upsert_by_date, upsert_by_date_and_code




def _call_with_retry(func, max_retries=3, base_sleep=2, **kwargs):
    for attempt in range(max_retries):
        try:
            return func(**kwargs)
        except Exception:
            if attempt >= max_retries - 1:
                raise
            time.sleep(base_sleep * (attempt + 1))
    return None

def _today_yyyymmdd():
    return datetime.now().strftime("%Y%m%d")




def _month_ranges(start_date, end_date):
    start = datetime.strptime(start_date, "%Y%m%d")
    end = datetime.strptime(end_date, "%Y%m%d")
    cur = start.replace(day=1)
    while cur <= end:
        next_month = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)
        month_end = next_month - timedelta(days=1)
        range_start = cur if cur > start else start
        range_end = month_end if month_end < end else end
        yield range_start.strftime("%Y%m%d"), range_end.strftime("%Y%m%d")
        cur = next_month

def _get_trade_dates(pro, start_date, end_date):
    try:
        cal = pro.trade_cal(exchange="", start_date=start_date, end_date=end_date, is_open="1", fields="cal_date")
    except Exception:
        return None
    if cal is None or cal.empty:
        return []
    return cal["cal_date"].tolist()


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

    try:
        stock_basic = pro.stock_basic(
            exchange="",
            list_status="L",
            fields="ts_code,name,industry,list_date",
        )
    except Exception:
        stock_basic = None

    if stock_basic is not None and not stock_basic.empty:
        stock_basic["is_st"] = stock_basic["name"].str.contains("ST", case=False, na=False).astype(int)
        conn.execute("DELETE FROM meta_stock")
        conn.commit()
        stock_basic.to_sql("meta_stock", conn, if_exists="append", index=False)

    trade_dates = _get_trade_dates(pro, start_date, end_date)
    if trade_dates:
        for trade_date in trade_dates:
            daily = _call_with_retry(pro.daily, trade_date=trade_date)
            if daily is not None and not daily.empty:
                daily = daily[["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount", "pct_chg"]]
                upsert_by_date(conn, "daily_bar", daily, "trade_date")

            adj = _call_with_retry(pro.adj_factor, trade_date=trade_date)
            if adj is not None and not adj.empty:
                adj = adj[["ts_code", "trade_date", "adj_factor"]]
                upsert_by_date(conn, "adj_factor", adj, "trade_date")

            time.sleep(0.5)

            time.sleep(0.5)
    else:
        for range_start, range_end in _month_ranges(start_date, end_date):
            daily = _call_with_retry(pro.daily, start_date=range_start, end_date=range_end)
            if daily is not None and not daily.empty:
                daily = daily[["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount", "pct_chg"]]
                upsert_by_date(conn, "daily_bar", daily, "trade_date")

            adj = _call_with_retry(pro.adj_factor, start_date=range_start, end_date=range_end)
            if adj is not None and not adj.empty:
                adj = adj[["ts_code", "trade_date", "adj_factor"]]
                upsert_by_date(conn, "adj_factor", adj, "trade_date")

            time.sleep(0.5)

            time.sleep(0.5)

    index_frames = []
    for code in INDEX_CODES:
        try:
            idx = _call_with_retry(pro.index_daily, ts_code=code, start_date=start_date, end_date=end_date)
        except Exception:
            idx = None
        if idx is not None and not idx.empty:
            idx = idx[["ts_code", "trade_date", "open", "high", "low", "close", "vol", "amount", "pct_chg"]]
            index_frames.append(idx)
    if index_frames:
        index_all = pd.concat(index_frames, ignore_index=True)
        upsert_by_date_and_code(conn, "index_daily", index_all, "trade_date", "ts_code")

    conn.close()
    print("Data fetch completed.")


if __name__ == "__main__":
    main()
