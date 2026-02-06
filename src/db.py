import sqlite3
from pathlib import Path
from config import DB_PATH


def get_conn():
    db_path = Path(DB_PATH)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(db_path)


def init_db(conn):
    cur = conn.cursor()
    cur.execute('''
        CREATE TABLE IF NOT EXISTS meta_stock (
            ts_code TEXT PRIMARY KEY,
            name TEXT,
            industry TEXT,
            list_date TEXT,
            is_st INTEGER
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS daily_bar (
            ts_code TEXT,
            trade_date TEXT,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            vol REAL,
            amount REAL,
            pct_chg REAL,
            PRIMARY KEY (ts_code, trade_date)
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS adj_factor (
            ts_code TEXT,
            trade_date TEXT,
            adj_factor REAL,
            PRIMARY KEY (ts_code, trade_date)
        )
    ''')
    cur.execute('''
        CREATE TABLE IF NOT EXISTS index_daily (
            ts_code TEXT,
            trade_date TEXT,
            open REAL,
            high REAL,
            low REAL,
            close REAL,
            vol REAL,
            amount REAL,
            pct_chg REAL,
            PRIMARY KEY (ts_code, trade_date)
        )
    ''')
    conn.commit()


def upsert_by_date(conn, table, df, date_col):
    if df.empty:
        return
    dates = sorted(df[date_col].dropna().unique().tolist())
    if not dates:
        return
    placeholders = ",".join(["?"] * len(dates))
    conn.execute(f"DELETE FROM {table} WHERE {date_col} IN ({placeholders})", dates)
    df.to_sql(table, conn, if_exists="append", index=False)
    conn.commit()


def upsert_by_date_and_code(conn, table, df, date_col, code_col):
    if df.empty:
        return
    for code, sub in df.groupby(code_col):
        dates = sorted(sub[date_col].dropna().unique().tolist())
        if not dates:
            continue
        placeholders = ",".join(["?"] * len(dates))
        params = [code] + dates
        conn.execute(
            f"DELETE FROM {table} WHERE {code_col} = ? AND {date_col} IN ({placeholders})",
            params,
        )
    df.to_sql(table, conn, if_exists="append", index=False)
    conn.commit()
