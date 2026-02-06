import pandas as pd
import numpy as np


def add_features(df):
    df = df.sort_values(["ts_code", "trade_date"]).copy()
    grouped = df.groupby("ts_code", group_keys=False)

    # === Price and Return Features ===
    df["ret_1"] = grouped["close"].pct_change(1)
    df["ret_3"] = grouped["close"].pct_change(3)
    df["ret_5"] = grouped["close"].pct_change(5)
    df["ret_10"] = grouped["close"].pct_change(10)
    df["ret_20"] = grouped["close"].pct_change(20)

    # === Volatility Features ===
    df["vol_5"] = grouped["ret_1"].rolling(5).std().reset_index(level=0, drop=True)
    df["vol_10"] = grouped["ret_1"].rolling(10).std().reset_index(level=0, drop=True)
    df["vol_20"] = grouped["ret_1"].rolling(20).std().reset_index(level=0, drop=True)

    # === ATR (Average True Range) ===
    prev_close = grouped["close"].shift(1)
    tr1 = df["high"] - df["low"]
    tr2 = (df["high"] - prev_close).abs()
    tr3 = (df["low"] - prev_close).abs()
    df["tr"] = np.maximum.reduce([tr1, tr2, tr3])
    df["atr_14"] = grouped["tr"].rolling(14).mean().reset_index(level=0, drop=True)

    # === Volume Features ===
    df["vol_ma_5"] = grouped["vol"].rolling(5).mean().reset_index(level=0, drop=True)
    df["vol_ma_20"] = grouped["vol"].rolling(20).mean().reset_index(level=0, drop=True)
    df["vol_ratio"] = df["vol"] / df["vol_ma_5"]
    df["turnover"] = df["vol"] * df["close"]  # Approximate turnover
    df["turnover_ma_20"] = grouped["turnover"].rolling(20).mean().reset_index(level=0, drop=True)

    # === Moving Average Features ===
    df["ma_5"] = grouped["close"].rolling(5).mean().reset_index(level=0, drop=True)
    df["ma_10"] = grouped["close"].rolling(10).mean().reset_index(level=0, drop=True)
    df["ma_20"] = grouped["close"].rolling(20).mean().reset_index(level=0, drop=True)
    df["ma_5_slope"] = df["ma_5"] / grouped["ma_5"].shift(3) - 1
    df["ma_10_slope"] = df["ma_10"] / grouped["ma_10"].shift(3) - 1

    # === Risk-Adjusted Returns ===
    df["sharpe_5"] = df["ret_5"] / (df["vol_5"] + 1e-6)
    df["sharpe_10"] = df["ret_10"] / (df["vol_10"] + 1e-6)

    # === Reversal Factors (short-term mean reversion) ===
    df["reversal_1"] = -df["ret_1"]  # Negative of 1-day return (reversal signal)

    # === Momentum Factors (medium-term continuation) ===
    df["momentum_5_20"] = df["ret_5"] - df["ret_20"]  # Recent vs longer-term momentum

    # === Quality Filters ===
    df["is_penny"] = (df["close"] < 3.0).astype(int)  # Flag penny stocks
    df["is_low_liquidity"] = (df["turnover_ma_20"] < df["turnover_ma_20"].quantile(0.2)).astype(int)

    # === Improved Scoring Formula ===
    # Combine momentum, reversal, volume, and risk-adjusted signals
    df["score"] = (
        0.3 * df["sharpe_10"].fillna(0)  # Risk-adjusted medium-term momentum
        + 0.2 * df["ret_5"].fillna(0)  # Short-term momentum
        - 0.1 * df["ret_20"].fillna(0)  # Contrarian to longer-term (fade extremes)
        + 0.15 * df["reversal_1"].fillna(0)  # Short-term reversal
        + 0.1 * df["vol_ratio"].fillna(0)  # Volume surge
        + 0.1 * df["ma_5_slope"].fillna(0)  # Trend strength
        + 0.05 * df["momentum_5_20"].fillna(0)  # Momentum differential
    )

    # Penalize low-quality stocks
    df.loc[df["is_penny"] == 1, "score"] = df.loc[df["is_penny"] == 1, "score"] - 0.5
    df.loc[df["is_low_liquidity"] == 1, "score"] = df.loc[df["is_low_liquidity"] == 1, "score"] - 0.3

    # Filter out extreme volatility (likely data errors or suspended stocks)
    df.loc[df["vol_20"] > 0.15, "score"] = -999  # Mark as invalid

    return df
