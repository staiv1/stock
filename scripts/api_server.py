import json
import sqlite3
import sys
from datetime import datetime, timezone
from dataclasses import fields
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd

from config import DB_PATH
from src.backtest import BacktestConfig, apply_ml_scores, load_daily, run_backtest
from src.factors import FactorLibrary, compute_composite_score


def _coerce_value(field_type, value):
    if value is None:
        return value
    try:
        if field_type is int:
            return int(value)
        if field_type is float:
            return float(value)
        if field_type is str:
            return str(value)
    except (TypeError, ValueError):
        return value
    return value


def _label_stock_view(score, ret_5, ma_5_slope):
    if score is None:
        return "观望"
    if ret_5 is not None and ma_5_slope is not None:
        if score >= 0.15 and ret_5 > 0 and ma_5_slope > 0:
            return "看好"
        if score < 0.06 or ret_5 < -0.03:
            return "谨慎"
    return "观望"


def _label_sector_trend(avg_ret_5, avg_ma_5_slope):
    if avg_ret_5 is None or avg_ma_5_slope is None:
        return "数据不足"
    if avg_ret_5 > 0.02 and avg_ma_5_slope > 0:
        return "上行"
    if avg_ret_5 < -0.02 and avg_ma_5_slope < 0:
        return "下行"
    return "震荡"


def _label_sector_outlook(avg_score, breadth):
    if avg_score is None or breadth is None:
        return "中性"
    if avg_score >= 0.12 and breadth >= 0.55:
        return "看好"
    if avg_score < 0.04 or breadth < 0.45:
        return "谨慎"
    return "中性"


def _safe_float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _filter_config(payload: dict) -> dict:
    allowed_fields = {f.name: f.type for f in fields(BacktestConfig)}
    filtered = {}
    for key, value in payload.items():
        if key in allowed_fields:
            filtered[key] = _coerce_value(allowed_fields[key], value)
    return filtered

def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        """
        create table if not exists backtest_runs (
            id integer primary key autoincrement,
            timestamp text not null,
            config_json text not null,
            final_value real not null,
            total_return_pct real not null,
            max_drawdown_pct real not null
        )
        """
    )
    conn.execute(
        """
        create table if not exists backtest_default (
            id integer primary key check (id = 1),
            config_json text not null,
            updated_at text not null
        )
        """
    )
    conn.commit()
    return conn


class Handler(BaseHTTPRequestHandler):
    def _send(self, status_code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self._send(204, {})

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path not in {"/api/run", "/api/default", "/api/signals"}:
            self._send(404, {"error": "Not found"})
            return

        content_length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(content_length)
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else {}
        except json.JSONDecodeError:
            self._send(400, {"error": "Invalid JSON"})
            return

        if parsed.path == "/api/default":
            try:
                filtered = _filter_config(payload)
                conn = _get_conn()
                with conn:
                    conn.execute(
                        """
                        insert into backtest_default (id, config_json, updated_at)
                        values (1, ?, ?)
                        on conflict(id) do update set
                            config_json = excluded.config_json,
                            updated_at = excluded.updated_at
                        """,
                        (json.dumps(filtered, ensure_ascii=True), datetime.now(timezone.utc).isoformat()),
                    )
                conn.close()
            except Exception as exc:
                self._send(500, {"error": str(exc)})
                return
            self._send(200, {"status": "ok", "default_config": filtered})
            return

        if parsed.path == "/api/signals":
            try:
                filtered = _filter_config(payload)
                config = BacktestConfig(**filtered)
                df = load_daily()
                if df.empty:
                    self._send(400, {"error": "daily_bar is empty"})
                    return
                df = FactorLibrary.compute_all_factors(df)
                df = compute_composite_score(df)
                df["score"] = df["composite_score"]
                df = df.sort_values(["trade_date", "ts_code"]).reset_index(drop=True)
                try:
                    conn = sqlite3.connect(DB_PATH)
                    meta = pd.read_sql_query("SELECT ts_code, name, industry FROM meta_stock", conn)
                    conn.close()
                    if not meta.empty:
                        meta["industry"] = meta["industry"].fillna("").replace("", "未知")
                    else:
                        meta = pd.DataFrame(columns=["ts_code", "name", "industry"])
                except Exception:
                    meta = pd.DataFrame(columns=["ts_code", "name", "industry"])
                dates = sorted(df["trade_date"].unique())
                if config.model_type == "xgboost":
                    df, _ = apply_ml_scores(df, dates, config)
                last_date = df["trade_date"].max()
                day = df[df["trade_date"] == last_date].copy()
                if not meta.empty:
                    day = day.merge(meta, on="ts_code", how="left")
                else:
                    day["name"] = ""
                    day["industry"] = "未知"
                day["industry"] = day["industry"].fillna("未知")
                day["name"] = day["name"].fillna("")
                scores = day[["ts_code", "score"]].dropna()
                scores = scores[scores["score"] > config.min_score]
                scores = scores.sort_values("score", ascending=False)
                top_n = config.max_positions * 2
                candidates = []
                for _, row in day.set_index("ts_code").loc[scores.head(top_n)["ts_code"]].reset_index().iterrows():
                    score = _safe_float(row.get("score"))
                    ret_1 = _safe_float(row.get("ret_1"))
                    ret_5 = _safe_float(row.get("ret_5"))
                    ret_20 = _safe_float(row.get("ret_20"))
                    ma_5_slope = _safe_float(row.get("ma_5_slope"))
                    vol_ratio_20 = _safe_float(row.get("vol_ratio_20"))
                    rsi = _safe_float(row.get("rsi"))
                    candidates.append(
                        {
                            "ts_code": row.get("ts_code"),
                            "name": row.get("name", ""),
                            "industry": row.get("industry", "未知"),
                            "score": score,
                            "close": _safe_float(row.get("close")),
                            "ret_1": ret_1,
                            "ret_5": ret_5,
                            "ret_20": ret_20,
                            "vol_ratio_20": vol_ratio_20,
                            "rsi": rsi,
                            "trend": _label_sector_trend(ret_5, ma_5_slope),
                            "view": _label_stock_view(score, ret_5, ma_5_slope),
                        }
                    )

                sector_trends = []
                if not day.empty:
                    sector_day = day[
                        ["ts_code", "industry", "score", "ret_5", "ret_20", "ma_5_slope"]
                    ].copy()
                    sector_day["industry"] = sector_day["industry"].fillna("未知")
                    sector_summary = (
                        sector_day.groupby("industry")
                        .agg(
                            stock_count=("ts_code", "count"),
                            avg_score=("score", "mean"),
                            avg_ret_5=("ret_5", "mean"),
                            avg_ret_20=("ret_20", "mean"),
                            avg_ma_5_slope=("ma_5_slope", "mean"),
                            breadth_5=("ret_5", lambda x: (x > 0).mean()),
                        )
                        .sort_values("avg_score", ascending=False)
                    )
                    for industry, row in sector_summary.head(12).iterrows():
                        avg_score = _safe_float(row.get("avg_score"))
                        avg_ret_5 = _safe_float(row.get("avg_ret_5"))
                        avg_ret_20 = _safe_float(row.get("avg_ret_20"))
                        avg_ma_5_slope = _safe_float(row.get("avg_ma_5_slope"))
                        breadth = _safe_float(row.get("breadth_5"))
                        sector_trends.append(
                            {
                                "industry": industry,
                                "stock_count": int(row.get("stock_count", 0)),
                                "avg_score": avg_score,
                                "avg_ret_5": avg_ret_5,
                                "avg_ret_20": avg_ret_20,
                                "breadth_5": breadth,
                                "trend": _label_sector_trend(avg_ret_5, avg_ma_5_slope),
                                "outlook": _label_sector_outlook(avg_score, breadth),
                            }
                        )
                self._send(
                    200,
                    {
                        "as_of": last_date.strftime("%Y-%m-%d") if hasattr(last_date, "strftime") else str(last_date),
                        "candidates": candidates,
                        "sector_trends": sector_trends,
                        "note": "Research only. Not investment advice.",
                    },
                )
                return
            except Exception as exc:
                self._send(500, {"error": str(exc)})
                return

        try:
            config = BacktestConfig(**_filter_config(payload))
            results, stats, trade_summary = run_backtest(config)
        except Exception as exc:
            self._send(500, {"error": str(exc)})
            return

        results = results.reset_index()
        equity_curve = [
            {
                "date": row["date"].strftime("%Y-%m-%d"),
                "total_value": float(row["total_value"]),
                "equity_curve": float(row["equity_curve"]),
                "drawdown": float(row["drawdown"]),
            }
            for _, row in results.iterrows()
        ]

        filtered = _filter_config(payload)

        def _trade_to_json(trade):
            entry_date = trade.get("entry_date")
            exit_date = trade.get("exit_date")
            return {
                **trade,
                "entry_date": entry_date.strftime("%Y-%m-%d") if hasattr(entry_date, "strftime") else entry_date,
                "exit_date": exit_date.strftime("%Y-%m-%d") if hasattr(exit_date, "strftime") else exit_date,
            }

        response = {
            "stats": {
                "final_value": float(stats["final_value"]),
                "total_return_pct": float(stats["total_return_pct"]),
                "max_drawdown_pct": float(stats["max_drawdown_pct"]),
            },
            "equity_curve": equity_curve,
            "trade_metrics": trade_summary["metrics"],
            "trade_returns": trade_summary["returns"],
            "trades": [_trade_to_json(trade) for trade in trade_summary["trades"]],
            "applied_config": filtered,
            "final_position": {
                "cash": float(results.iloc[-1]["cash"]) if not results.empty else 0.0,
                "positions": int(results.iloc[-1]["positions"]) if not results.empty else 0,
                "total_value": float(results.iloc[-1]["total_value"]) if not results.empty else 0.0,
            },
        }

        try:
            conn = _get_conn()
            with conn:
                conn.execute(
                    """
                    insert into backtest_runs
                    (timestamp, config_json, final_value, total_return_pct, max_drawdown_pct)
                    values (?, ?, ?, ?, ?)
                    """,
                    (
                        datetime.now(timezone.utc).isoformat(),
                        json.dumps(filtered, ensure_ascii=True),
                        response["stats"]["final_value"],
                        response["stats"]["total_return_pct"],
                        response["stats"]["max_drawdown_pct"],
                    ),
                )
            conn.close()
        except Exception as exc:
            self._send(500, {"error": str(exc)})
            return

        self._send(200, response)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path not in {"/api/runs", "/api/default"}:
            self._send(404, {"error": "Not found"})
            return

        if parsed.path == "/api/default":
            try:
                conn = _get_conn()
                cur = conn.cursor()
                cur.execute("select config_json from backtest_default where id = 1")
                row = cur.fetchone()
                conn.close()
                if not row:
                    self._send(200, {"default_config": {}})
                    return
                payload = json.loads(row[0])
            except Exception as exc:
                self._send(500, {"error": str(exc)})
                return
            self._send(200, {"default_config": payload})
            return

        try:
            conn = _get_conn()
            cur = conn.cursor()
            cur.execute(
                """
                select timestamp, config_json, final_value, total_return_pct, max_drawdown_pct
                from backtest_runs
                order by id desc
                limit 50
                """
            )
            rows = cur.fetchall()
            conn.close()
        except Exception as exc:
            self._send(500, {"error": str(exc)})
            return

        runs = []
        for ts, config_json, final_value, total_return_pct, max_drawdown_pct in rows:
            try:
                config = json.loads(config_json)
            except json.JSONDecodeError:
                config = {}
            runs.append(
                {
                    "timestamp": ts,
                    "config": config,
                    "stats": {
                        "final_value": final_value,
                        "total_return_pct": total_return_pct,
                        "max_drawdown_pct": max_drawdown_pct,
                    },
                }
            )

        self._send(200, {"runs": runs})


def main():
    server = HTTPServer(("0.0.0.0", 8000), Handler)
    print("API server running on http://localhost:8000")
    server.serve_forever()


if __name__ == "__main__":
    main()
