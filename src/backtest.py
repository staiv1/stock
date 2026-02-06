from dataclasses import dataclass
import sqlite3
import pandas as pd

from config import DB_PATH
from src.factors import FactorLibrary, compute_composite_score
from src.ml_models import XGBoostStockRanker, WalkForwardOptimizer, select_features, xgboost_available
from src.risk_management import RiskManager, DynamicStopLoss


@dataclass
class BacktestConfig:
    initial_capital: float = 100000.0
    max_positions: int = 5  # Increased from 4 for better diversification
    stop_loss: float = 0.08  # Tighter stop loss (8% instead of 10%)
    min_hold: int = 2
    max_hold: int = 5
    commission_rate: float = 0.0003
    stamp_tax: float = 0.001
    slippage_bps: float = 5.0
    min_score: float = 0.05  # Minimum score threshold to enter position
    position_sizing: str = "equal"  # "equal" or "score_weighted"
    max_position_size: float = 0.25
    max_portfolio_volatility: float = 0.30
    max_correlation: float = 0.70
    var_confidence: float = 0.95
    risk_window: int = 60
    risk_reduction_factor: float = 0.5
    max_drawdown_limit: float = 0.30
    max_var_pct: float = 0.05
    max_drawdown_stop: float = 0.30
    model_risk_off_threshold: float = 0.0
    model_stop_threshold: float = -0.01
    model_type: str = "composite"  # "composite" or "xgboost"
    ml_lookback_days: int = 5
    ml_train_days: int = 120
    ml_retrain_freq: int = 10
    ml_min_samples: int = 500
    ml_max_features: int = 20


def load_daily():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(
        "SELECT ts_code, trade_date, open, high, low, close, vol, amount, pct_chg FROM daily_bar",
        conn,
    )
    conn.close()

    if df.empty:
        return df

    df["trade_date"] = pd.to_datetime(df["trade_date"], format="%Y%m%d", errors="coerce")
    df = df.dropna(subset=["trade_date"]).copy()
    return df


def apply_ml_scores(df: pd.DataFrame, dates, config: BacktestConfig) -> tuple[pd.DataFrame, dict]:
    if not xgboost_available():
        raise SystemExit("XGBoost is not installed. Run: pip install xgboost")

    feature_cols = select_features(df, max_features=config.ml_max_features)
    if not feature_cols:
        raise SystemExit("No usable features found for ML model.")

    ranker = XGBoostStockRanker(
        lookback_days=config.ml_lookback_days,
        min_samples=config.ml_min_samples,
    )
    optimizer = WalkForwardOptimizer(
        train_days=config.ml_train_days,
        test_days=config.ml_retrain_freq,
        retrain_freq=config.ml_retrain_freq,
    )

    scores = pd.Series(index=df.index, dtype=float)
    stats = {
        "splits": 0,
        "trained_splits": 0,
        "scored_rows": 0,
        "feature_count": len(feature_cols),
    }
    for train_dates, test_dates in optimizer.generate_splits(dates):
        stats["splits"] += 1
        train_df = df[df["trade_date"].isin(train_dates)]
        train_end = train_dates[-1] if train_dates else None
        trained = ranker.train(train_df, feature_cols, train_end_date=train_end)
        if not trained:
            continue
        stats["trained_splits"] += 1

        test_df = df[df["trade_date"].isin(test_dates)]
        if test_df.empty:
            continue

        preds = ranker.predict(test_df)
        scores.loc[test_df.index] = preds

    stats["scored_rows"] = int(scores.notna().sum())
    df["ml_score"] = scores
    df["score"] = df["ml_score"].where(df["ml_score"].notna(), df["composite_score"])
    return df, stats


def filter_by_correlation(
    candidates: list[str],
    positions: dict,
    returns_window: pd.DataFrame,
    max_correlation: float,
) -> list[str]:
    if not candidates or not positions or returns_window.empty:
        return candidates

    held_codes = [code for code in positions.keys() if code in returns_window.columns]
    if not held_codes:
        return candidates

    filtered = []
    for code in candidates:
        if code not in returns_window.columns:
            filtered.append(code)
            continue

        corr_series = returns_window[held_codes].corrwith(returns_window[code])
        if corr_series.dropna().empty:
            filtered.append(code)
            continue

        max_corr = corr_series.abs().max()
        if max_corr <= max_correlation:
            filtered.append(code)

    return filtered


def run_backtest(config: BacktestConfig):
    df = load_daily()
    if df.empty:
        raise SystemExit("daily_bar is empty; run fetch_daily_free.py first")

    df = FactorLibrary.compute_all_factors(df)
    df = compute_composite_score(df)
    df["score"] = df["composite_score"]
    df = df.sort_values(["trade_date", "ts_code"]).reset_index(drop=True)
    returns_pivot = df.pivot(index="trade_date", columns="ts_code", values="ret_1")

    dates = sorted(df["trade_date"].unique())
    if len(dates) < 2:
        raise SystemExit("not enough trading days for backtest")

    if config.model_type == "xgboost":
        df, ml_stats = apply_ml_scores(df, dates, config)
        if ml_stats["trained_splits"] == 0 or ml_stats["scored_rows"] == 0:
            print(
                "ML warning: no usable XGBoost scores. "
                f"splits={ml_stats['splits']}, trained={ml_stats['trained_splits']}, "
                f"scored_rows={ml_stats['scored_rows']}, features={ml_stats['feature_count']}"
            )
        else:
            print(
                "ML info: "
                f"splits={ml_stats['splits']}, trained={ml_stats['trained_splits']}, "
                f"scored_rows={ml_stats['scored_rows']}, features={ml_stats['feature_count']}"
            )

    by_date = {d: sub for d, sub in df.groupby("trade_date")}

    risk_manager = RiskManager(
        max_position_size=config.max_position_size,
        max_portfolio_volatility=config.max_portfolio_volatility,
        max_correlation=config.max_correlation,
        var_confidence=config.var_confidence,
    )
    stop_loss = DynamicStopLoss(base_stop_loss=config.stop_loss)

    cash = config.initial_capital
    positions = {}
    pending_buys = []
    portfolio_returns = []
    last_close_prices = {}
    peak_value = config.initial_capital
    trades = []

    records = []

    for i, date in enumerate(dates):
        day = by_date.get(date)
        if day is None or day.empty:
            continue

        reduce_risk = False
        block_new_buys = False
        hard_stop = False
        if i > 0 and positions and last_close_prices:
            prev_date = dates[i - 1]
            returns_window = returns_pivot.loc[:prev_date].tail(config.risk_window)
            portfolio_metrics = risk_manager.calculate_portfolio_metrics(
                positions, last_close_prices, returns_window
            )
            recent_returns = pd.Series(portfolio_returns[-config.risk_window:])
            reduce_risk = risk_manager.should_reduce_risk(portfolio_metrics, recent_returns)
            if portfolio_metrics.get("portfolio_value", 0) > 0 and not recent_returns.empty:
                var_amount = risk_manager.calculate_var(
                    portfolio_metrics["portfolio_value"],
                    recent_returns,
                    horizon_days=1,
                )
                if (var_amount / portfolio_metrics["portfolio_value"]) > config.max_var_pct:
                    reduce_risk = True

        if records:
            peak_value = max(peak_value, records[-1]["total_value"])
            current_dd = (records[-1]["total_value"] / peak_value) - 1 if peak_value > 0 else 0.0
            if current_dd <= -config.max_drawdown_limit:
                block_new_buys = True
            if current_dd <= -config.max_drawdown_stop:
                hard_stop = True

        if config.model_type == "xgboost":
            score_series = day["score"].dropna()
            if not score_series.empty:
                top_n = min(len(score_series), config.max_positions * 2)
                top_mean = score_series.nlargest(top_n).mean()
                if top_mean <= config.model_risk_off_threshold:
                    reduce_risk = True
                if top_mean <= config.model_stop_threshold:
                    block_new_buys = True

        if pending_buys:
            open_prices = day.set_index("ts_code")["open"].to_dict()
            scores_dict = day.set_index("ts_code")["score"].to_dict()
            slots = config.max_positions - len(positions)
            if slots > 0 and not block_new_buys and not hard_stop:
                buy_list = pending_buys[:slots]
                prev_date = dates[i - 1] if i > 0 else None
                if prev_date is not None:
                    returns_window = returns_pivot.loc[:prev_date].tail(config.risk_window)
                    buy_list = filter_by_correlation(
                        buy_list,
                        positions,
                        returns_window,
                        config.max_correlation,
                    )

                available_cash = cash * (config.risk_reduction_factor if reduce_risk else 1.0)
                portfolio_value_for_sizing = available_cash
                for code, pos in positions.items():
                    price = open_prices.get(code, pos.get("entry_price", 0))
                    if price > 0:
                        portfolio_value_for_sizing += pos["shares"] * price

                position_sizes = risk_manager.calculate_position_sizes(
                    buy_list,
                    scores_dict,
                    positions,
                    available_cash,
                    portfolio_value_for_sizing,
                    method=config.position_sizing,
                )

                for code in buy_list:
                    alloc = position_sizes.get(code, 0)
                    if alloc <= 0:
                        continue
                    price = open_prices.get(code)
                    if price is None or price <= 0:
                        continue
                    price = price * (1 + config.slippage_bps / 10000.0)
                    shares = int(alloc // price)
                    if shares <= 0:
                        continue
                    cost = shares * price
                    fee = cost * config.commission_rate
                    total_cost = cost + fee
                    if total_cost > cash:
                        continue
                    cash -= total_cost
                    positions[code] = {
                        "entry_date": date,
                        "entry_price": price,
                        "shares": shares,
                        "holding_days": 0,
                        "highest_price": price,
                        "entry_cost": total_cost,
                    }
            pending_buys = []

        close_prices = day.set_index("ts_code")["close"].to_dict()
        atr_map = day.set_index("ts_code")["atr_14"].to_dict()
        for code, price in close_prices.items():
            if price is not None and price > 0:
                last_close_prices[code] = price

        exit_codes = []
        top_today = []
        if i < len(dates) - 1:
            scores = day[["ts_code", "score"]].dropna()
            # Filter by minimum score threshold and positive scores
            scores = scores[scores["score"] > config.min_score]
            scores = scores.sort_values("score", ascending=False)
            # Select top stocks up to 2x max_positions for diversification
            top_today = scores["ts_code"].head(config.max_positions * 2).tolist()

        for code, pos in positions.items():
            close_price = close_prices.get(code)
            if close_price is None or close_price <= 0:
                close_price = last_close_prices.get(code, pos.get("entry_price", 0))
            if close_price <= 0:
                continue
            if close_price > pos.get("highest_price", close_price):
                pos["highest_price"] = close_price
            ret = close_price / pos["entry_price"] - 1
            hold = pos["holding_days"]

            atr = atr_map.get(code)
            if stop_loss.should_exit(
                pos["entry_price"],
                close_price,
                atr=atr,
                highest_price=pos.get("highest_price"),
            ):
                exit_codes.append(code)
            elif hold >= config.max_hold:
                exit_codes.append(code)
            elif hold >= config.min_hold and code not in top_today:
                exit_codes.append(code)

        if hard_stop and positions:
            exit_codes = list(set(exit_codes) | set(positions.keys()))

        for code in exit_codes:
            pos = positions.pop(code, None)
            if not pos:
                continue
            price = close_prices.get(code)
            if price is None or price <= 0:
                price = last_close_prices.get(code, pos.get("entry_price", 0))
            if price <= 0:
                continue
            price = price * (1 - config.slippage_bps / 10000.0)
            proceeds = pos["shares"] * price
            fee = proceeds * config.commission_rate
            tax = proceeds * config.stamp_tax
            net_proceeds = proceeds - fee - tax
            cash += net_proceeds
            entry_cost = pos.get("entry_cost", pos["shares"] * pos["entry_price"])
            pnl = net_proceeds - entry_cost
            ret_pct = (pnl / entry_cost) * 100 if entry_cost > 0 else 0.0
            trades.append(
                {
                    "ts_code": code,
                    "entry_date": pos["entry_date"],
                    "exit_date": date,
                    "entry_price": pos["entry_price"],
                    "exit_price": price,
                    "shares": pos["shares"],
                    "holding_days": pos["holding_days"],
                    "pnl": pnl,
                    "return_pct": ret_pct,
                }
            )

        if i < len(dates) - 1 and not block_new_buys and not hard_stop:
            slots = config.max_positions - len(positions)
            if slots > 0:
                pending_buys = [c for c in top_today if c not in positions][:slots]
        elif block_new_buys or hard_stop:
            pending_buys = []

        for code in positions:
            positions[code]["holding_days"] += 1

        total_value = cash
        for code, pos in positions.items():
            price = close_prices.get(code)
            if price is None or price <= 0:
                price = last_close_prices.get(code, pos.get("entry_price", 0))
            if price <= 0:
                continue
            total_value += pos["shares"] * price

        records.append({"date": date, "total_value": total_value, "cash": cash, "positions": len(positions)})
        if records:
            if len(records) == 1:
                portfolio_returns.append(0.0)
            else:
                prev_value = records[-2]["total_value"]
                portfolio_returns.append((total_value / prev_value) - 1 if prev_value > 0 else 0.0)

        for code, price in close_prices.items():
            if price is not None and price > 0:
                last_close_prices[code] = price

    results = pd.DataFrame(records).set_index("date")
    results["daily_return"] = results["total_value"].pct_change().fillna(0)
    results["equity_curve"] = results["total_value"] / config.initial_capital
    results["drawdown"] = results["equity_curve"] / results["equity_curve"].cummax() - 1

    # Final liquidation to close remaining positions for trade log.
    if positions:
        final_date = results.index[-1] if not results.empty else None
        for code, pos in list(positions.items()):
            price = last_close_prices.get(code, pos.get("entry_price", 0))
            if price <= 0:
                continue
            proceeds = pos["shares"] * price
            fee = proceeds * config.commission_rate
            tax = proceeds * config.stamp_tax
            net_proceeds = proceeds - fee - tax
            entry_cost = pos.get("entry_cost", pos["shares"] * pos["entry_price"])
            pnl = net_proceeds - entry_cost
            ret_pct = (pnl / entry_cost) * 100 if entry_cost > 0 else 0.0
            trades.append(
                {
                    "ts_code": code,
                    "entry_date": pos["entry_date"],
                    "exit_date": final_date,
                    "entry_price": pos["entry_price"],
                    "exit_price": price,
                    "shares": pos["shares"],
                    "holding_days": pos["holding_days"],
                    "pnl": pnl,
                    "return_pct": ret_pct,
                }
            )
        positions = {}

    stats = {
        "final_value": results["total_value"].iloc[-1],
        "total_return_pct": (results["equity_curve"].iloc[-1] - 1) * 100,
        "max_drawdown_pct": results["drawdown"].min() * 100,
    }

    trade_metrics = {
        "total_trades": len(trades),
        "win_rate_pct": 0.0,
        "avg_win_pct": 0.0,
        "avg_loss_pct": 0.0,
        "profit_factor": 0.0,
        "avg_hold_days": 0.0,
        "max_win_pct": 0.0,
        "max_loss_pct": 0.0,
    }
    if trades:
        wins = [t for t in trades if t["pnl"] > 0]
        losses = [t for t in trades if t["pnl"] < 0]
        trade_metrics["win_rate_pct"] = (len(wins) / len(trades)) * 100
        trade_metrics["avg_win_pct"] = (
            sum(t["return_pct"] for t in wins) / len(wins) if wins else 0.0
        )
        trade_metrics["avg_loss_pct"] = (
            sum(t["return_pct"] for t in losses) / len(losses) if losses else 0.0
        )
        sum_wins = sum(t["pnl"] for t in wins)
        sum_losses = sum(abs(t["pnl"]) for t in losses)
        trade_metrics["profit_factor"] = (sum_wins / sum_losses) if sum_losses > 0 else 0.0
        trade_metrics["avg_hold_days"] = sum(t["holding_days"] for t in trades) / len(trades)
        trade_metrics["max_win_pct"] = max(t["return_pct"] for t in trades)
        trade_metrics["max_loss_pct"] = min(t["return_pct"] for t in trades)

    trade_summary = {
        "metrics": trade_metrics,
        "returns": [t["return_pct"] for t in trades],
        "trades": trades,
    }

    return results, stats, trade_summary
