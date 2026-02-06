"""
Comprehensive Factor Library for Quantitative Trading

This module implements standard quantitative factors used in stock selection.
Factors are organized into categories: momentum, reversal, volatility, volume, quality.
"""

import pandas as pd
import numpy as np


class FactorLibrary:
    """Factory class for computing various quantitative factors"""

    @staticmethod
    def compute_all_factors(df):
        """
        Compute all available factors for the given dataframe.

        Args:
            df: DataFrame with columns [ts_code, trade_date, open, high, low, close, vol, amount]

        Returns:
            DataFrame with all computed factors
        """
        df = df.sort_values(["ts_code", "trade_date"]).copy()
        grouped = df.groupby("ts_code", group_keys=False)

        # Compute each factor category
        df = FactorLibrary._momentum_factors(df, grouped)
        df = FactorLibrary._reversal_factors(df, grouped)
        df = FactorLibrary._volatility_factors(df, grouped)
        df = FactorLibrary._volume_factors(df, grouped)
        df = FactorLibrary._technical_factors(df, grouped)
        df = FactorLibrary._quality_filters(df, grouped)

        return df

    @staticmethod
    def _momentum_factors(df, grouped):
        """Momentum factors: trend-following signals"""
        # Returns over various horizons
        df["ret_1"] = grouped["close"].pct_change(1)
        df["ret_3"] = grouped["close"].pct_change(3)
        df["ret_5"] = grouped["close"].pct_change(5)
        df["ret_10"] = grouped["close"].pct_change(10)
        df["ret_20"] = grouped["close"].pct_change(20)
        df["ret_60"] = grouped["close"].pct_change(60)

        # Momentum strength (recent vs longer-term)
        df["momentum_5_20"] = df["ret_5"] - df["ret_20"]
        df["momentum_10_60"] = df["ret_10"] - df["ret_60"]

        # Acceleration (change in momentum)
        df["momentum_accel"] = grouped["ret_5"].diff(5)

        return df

    @staticmethod
    def _reversal_factors(df, grouped):
        """Reversal factors: mean-reversion signals"""
        # Short-term reversal (1-day)
        df["reversal_1"] = -df["ret_1"]

        # Overnight gap reversal
        df["gap"] = (df["open"] - grouped["close"].shift(1)) / grouped["close"].shift(1)
        df["gap_reversal"] = -df["gap"]

        # Distance from moving averages (mean reversion signal)
        df["ma_20"] = grouped["close"].rolling(20).mean().reset_index(level=0, drop=True)
        df["ma_60"] = grouped["close"].rolling(60).mean().reset_index(level=0, drop=True)
        df["dist_from_ma20"] = (df["close"] - df["ma_20"]) / df["ma_20"]
        df["dist_from_ma60"] = (df["close"] - df["ma_60"]) / df["ma_60"]

        # Reversal from extremes
        df["reversal_from_high"] = -(df["close"] - grouped["high"].rolling(20).max().reset_index(level=0, drop=True)) / df["close"]
        df["reversal_from_low"] = (df["close"] - grouped["low"].rolling(20).min().reset_index(level=0, drop=True)) / df["close"]

        return df

    @staticmethod
    def _volatility_factors(df, grouped):
        """Volatility factors: risk and uncertainty measures"""
        # Historical volatility over various windows
        df["vol_5"] = grouped["ret_1"].rolling(5).std().reset_index(level=0, drop=True)
        df["vol_10"] = grouped["ret_1"].rolling(10).std().reset_index(level=0, drop=True)
        df["vol_20"] = grouped["ret_1"].rolling(20).std().reset_index(level=0, drop=True)
        df["vol_60"] = grouped["ret_1"].rolling(60).std().reset_index(level=0, drop=True)

        # ATR (Average True Range)
        prev_close = grouped["close"].shift(1)
        tr1 = df["high"] - df["low"]
        tr2 = (df["high"] - prev_close).abs()
        tr3 = (df["low"] - prev_close).abs()
        df["tr"] = np.maximum.reduce([tr1, tr2, tr3])
        df["atr_14"] = grouped["tr"].rolling(14).mean().reset_index(level=0, drop=True)

        # Volatility trend (increasing or decreasing volatility)
        df["vol_trend"] = df["vol_5"] / (df["vol_20"] + 1e-6) - 1

        # Risk-adjusted returns (Sharpe-like ratios)
        df["sharpe_5"] = df["ret_5"] / (df["vol_5"] + 1e-6)
        df["sharpe_10"] = df["ret_10"] / (df["vol_10"] + 1e-6)
        df["sharpe_20"] = df["ret_20"] / (df["vol_20"] + 1e-6)

        # Intraday volatility (high-low range)
        df["intraday_range"] = (df["high"] - df["low"]) / df["close"]
        df["avg_intraday_range_20"] = grouped["intraday_range"].rolling(20).mean().reset_index(level=0, drop=True)

        return df

    @staticmethod
    def _volume_factors(df, grouped):
        """Volume factors: liquidity and trading activity"""
        # Volume moving averages
        df["vol_ma_5"] = grouped["vol"].rolling(5).mean().reset_index(level=0, drop=True)
        df["vol_ma_20"] = grouped["vol"].rolling(20).mean().reset_index(level=0, drop=True)
        df["vol_ma_60"] = grouped["vol"].rolling(60).mean().reset_index(level=0, drop=True)

        # Volume ratios (surge detection)
        df["vol_ratio_5"] = df["vol"] / (df["vol_ma_5"] + 1e-6)
        df["vol_ratio_20"] = df["vol"] / (df["vol_ma_20"] + 1e-6)

        # Volume trend
        df["vol_trend"] = (df["vol_ma_5"] - df["vol_ma_20"]) / (df["vol_ma_20"] + 1e-6)

        # Turnover (approximate)
        df["turnover"] = df["vol"] * df["close"]
        df["turnover_ma_20"] = grouped["turnover"].rolling(20).mean().reset_index(level=0, drop=True)
        df["turnover_ratio"] = df["turnover"] / (df["turnover_ma_20"] + 1e-6)

        # Amount-based features
        if "amount" in df.columns:
            df["amount_ma_20"] = grouped["amount"].rolling(20).mean().reset_index(level=0, drop=True)
            df["amount_ratio"] = df["amount"] / (df["amount_ma_20"] + 1e-6)

        return df

    @staticmethod
    def _technical_factors(df, grouped):
        """Technical indicators: moving averages, trends, patterns"""
        # Moving averages
        df["ma_5"] = grouped["close"].rolling(5).mean().reset_index(level=0, drop=True)
        df["ma_10"] = grouped["close"].rolling(10).mean().reset_index(level=0, drop=True)
        df["ma_20"] = grouped["close"].rolling(20).mean().reset_index(level=0, drop=True)
        df["ma_60"] = grouped["close"].rolling(60).mean().reset_index(level=0, drop=True)

        # MA slopes (trend strength)
        df["ma_5_slope"] = df["ma_5"] / grouped["ma_5"].shift(3) - 1
        df["ma_10_slope"] = df["ma_10"] / grouped["ma_10"].shift(3) - 1
        df["ma_20_slope"] = df["ma_20"] / grouped["ma_20"].shift(5) - 1

        # MA crossovers
        df["ma_5_10_cross"] = (df["ma_5"] - df["ma_10"]) / df["ma_10"]
        df["ma_10_20_cross"] = (df["ma_10"] - df["ma_20"]) / df["ma_20"]

        # RSI-like indicator (simplified)
        df["price_change"] = grouped["close"].diff()
        df["gain"] = df["price_change"].clip(lower=0)
        df["loss"] = -df["price_change"].clip(upper=0)
        df["avg_gain"] = grouped["gain"].rolling(14).mean().reset_index(level=0, drop=True)
        df["avg_loss"] = grouped["loss"].rolling(14).mean().reset_index(level=0, drop=True)
        df["rs"] = df["avg_gain"] / (df["avg_loss"] + 1e-6)
        df["rsi"] = 100 - (100 / (1 + df["rs"]))
        df["rsi_normalized"] = (df["rsi"] - 50) / 50  # Normalize to [-1, 1]

        # Bollinger Band position
        df["bb_middle"] = df["ma_20"]
        df["bb_std"] = grouped["close"].rolling(20).std().reset_index(level=0, drop=True)
        df["bb_upper"] = df["bb_middle"] + 2 * df["bb_std"]
        df["bb_lower"] = df["bb_middle"] - 2 * df["bb_std"]
        df["bb_position"] = (df["close"] - df["bb_lower"]) / (df["bb_upper"] - df["bb_lower"] + 1e-6)

        return df

    @staticmethod
    def _quality_filters(df, grouped):
        """Quality filters: identify problematic stocks"""
        # Penny stocks
        df["is_penny"] = (df["close"] < 3.0).astype(int)

        # Low liquidity
        if "turnover_ma_20" in df.columns:
            turnover_threshold = df["turnover_ma_20"].quantile(0.2)
            df["is_low_liquidity"] = (df["turnover_ma_20"] < turnover_threshold).astype(int)
        else:
            df["is_low_liquidity"] = 0

        # Extreme volatility (likely data errors or suspended)
        df["is_extreme_vol"] = (df["vol_20"] > 0.15).astype(int)

        # Suspicious price movements (potential manipulation)
        df["is_suspicious"] = ((df["ret_1"].abs() > 0.095) & (df["vol_ratio_5"] > 5)).astype(int)

        # Overall quality score (0 = good, higher = worse)
        df["quality_penalty"] = (
            df["is_penny"] * 1.0
            + df["is_low_liquidity"] * 0.5
            + df["is_extreme_vol"] * 2.0
            + df["is_suspicious"] * 1.5
        )

        return df


def compute_composite_score(df, weights=None):
    """
    Compute a composite score from multiple factors.

    Args:
        df: DataFrame with computed factors
        weights: Dict of factor names to weights (optional)

    Returns:
        DataFrame with 'composite_score' column added
    """
    if weights is None:
        # Default weights (can be optimized via ML)
        weights = {
            # Momentum factors (positive = buy signal)
            "sharpe_10": 0.25,
            "ret_5": 0.15,
            "momentum_5_20": 0.10,

            # Reversal factors (positive = buy signal)
            "reversal_1": 0.10,
            "gap_reversal": 0.05,

            # Volume factors (positive = buy signal)
            "vol_ratio_20": 0.08,
            "turnover_ratio": 0.05,

            # Technical factors (positive = buy signal)
            "ma_5_slope": 0.08,
            "rsi_normalized": -0.05,  # Negative weight (contrarian)

            # Volatility factors (negative = prefer low vol)
            "vol_trend": -0.05,
        }

    # Compute weighted sum
    score = pd.Series(0.0, index=df.index)
    for factor, weight in weights.items():
        if factor in df.columns:
            score += weight * df[factor].fillna(0)

    df["composite_score"] = score

    # Apply quality penalty
    if "quality_penalty" in df.columns:
        df["composite_score"] = df["composite_score"] - df["quality_penalty"]

    # Mark invalid stocks
    if "is_extreme_vol" in df.columns:
        df.loc[df["is_extreme_vol"] == 1, "composite_score"] = -999

    return df
