"""
Machine Learning Models for Stock Selection

This module implements ML-based stock ranking models.
"""

import pandas as pd
import numpy as np
from typing import List, Tuple, Optional

try:
    import xgboost as xgb
    _HAS_XGBOOST = True
except ImportError:
    xgb = None
    _HAS_XGBOOST = False


def xgboost_available() -> bool:
    return _HAS_XGBOOST


class MLStockRanker:
    """
    Machine learning based stock ranking system.
    Uses a simple gradient boosting approach (can be extended with XGBoost/LightGBM).
    """

    def __init__(self, lookback_days: int = 5, min_samples: int = 100):
        """
        Args:
            lookback_days: Number of days to predict forward returns
            min_samples: Minimum samples required for training
        """
        self.lookback_days = lookback_days
        self.min_samples = min_samples
        self.model = None
        self.feature_cols = None
        self.is_trained = False

    def prepare_training_data(self, df: pd.DataFrame, feature_cols: List[str]) -> Tuple[pd.DataFrame, pd.Series]:
        """
        Prepare training data with forward returns as target.

        Args:
            df: DataFrame with features
            feature_cols: List of feature column names

        Returns:
            X (features), y (forward returns)
        """
        df = df.sort_values(["ts_code", "trade_date"]).copy()
        grouped = df.groupby("ts_code", group_keys=False)

        # Create target: forward return
        df["forward_ret"] = grouped["close"].pct_change(self.lookback_days).shift(-self.lookback_days)

        # Remove rows with missing target or features
        valid_mask = df["forward_ret"].notna()
        for col in feature_cols:
            if col in df.columns:
                valid_mask &= df[col].notna()

        df_valid = df[valid_mask].copy()

        if len(df_valid) < self.min_samples:
            return pd.DataFrame(), pd.Series(dtype=float)

        X = df_valid[feature_cols]
        y = df_valid["forward_ret"]

        return X, y

    def train(self, df: pd.DataFrame, feature_cols: List[str]) -> bool:
        """
        Train the model using historical data.

        Args:
            df: DataFrame with features
            feature_cols: List of feature column names

        Returns:
            True if training successful, False otherwise
        """
        X, y = self.prepare_training_data(df, feature_cols)

        if len(X) < self.min_samples:
            print(f"Insufficient training samples: {len(X)} < {self.min_samples}")
            return False

        # Simple linear model (can be replaced with XGBoost/LightGBM)
        # For now, use a weighted average approach based on correlation
        self.feature_cols = feature_cols
        self.weights = {}

        for col in feature_cols:
            if col in X.columns:
                # Calculate correlation with forward returns
                corr = X[col].corr(y)
                if pd.notna(corr):
                    self.weights[col] = corr
                else:
                    self.weights[col] = 0.0

        # Normalize weights
        total_abs_weight = sum(abs(w) for w in self.weights.values())
        if total_abs_weight > 0:
            self.weights = {k: v / total_abs_weight for k, v in self.weights.items()}

        self.is_trained = True
        return True

    def predict(self, df: pd.DataFrame) -> pd.Series:
        """
        Predict stock scores using trained model.

        Args:
            df: DataFrame with features

        Returns:
            Series of predicted scores
        """
        if not self.is_trained:
            return pd.Series(0.0, index=df.index)

        scores = pd.Series(0.0, index=df.index)

        for col, weight in self.weights.items():
            if col in df.columns:
                scores += weight * df[col].fillna(0)

        return scores


class XGBoostStockRanker:
    """
    XGBoost-based stock ranking system.
    """

    def __init__(self, lookback_days: int = 5, min_samples: int = 500, model_params: Optional[dict] = None):
        """
        Args:
            lookback_days: Number of days to predict forward returns
            min_samples: Minimum samples required for training
            model_params: Optional dict of XGBoost parameters
        """
        self.lookback_days = lookback_days
        self.min_samples = min_samples
        self.model_params = model_params or {
            "n_estimators": 200,
            "max_depth": 4,
            "learning_rate": 0.05,
            "subsample": 0.8,
            "colsample_bytree": 0.8,
            "objective": "reg:squarederror",
            "random_state": 42,
            "n_jobs": 4,
        }
        self.model = None
        self.feature_cols = None
        self.is_trained = False

    def prepare_training_data(
        self,
        df: pd.DataFrame,
        feature_cols: List[str],
        train_end_date: Optional[pd.Timestamp] = None,
    ) -> Tuple[pd.DataFrame, pd.Series]:
        """
        Prepare training data with forward returns as target.

        Args:
            df: DataFrame with features
            feature_cols: List of feature column names
            train_end_date: Optional end date to prevent leakage

        Returns:
            X (features), y (forward returns)
        """
        df = df.sort_values(["ts_code", "trade_date"]).copy()
        grouped = df.groupby("ts_code", group_keys=False)

        df["forward_ret"] = grouped["close"].pct_change(self.lookback_days).shift(-self.lookback_days)
        df["future_date"] = grouped["trade_date"].shift(-self.lookback_days)

        valid_mask = df["forward_ret"].notna()
        for col in feature_cols:
            if col in df.columns:
                valid_mask &= df[col].notna()

        if train_end_date is not None:
            valid_mask &= df["future_date"].notna()
            valid_mask &= df["future_date"] <= train_end_date

        df_valid = df[valid_mask].copy()

        if len(df_valid) < self.min_samples:
            return pd.DataFrame(), pd.Series(dtype=float)

        X = df_valid[feature_cols]
        y = df_valid["forward_ret"]

        return X, y

    def train(self, df: pd.DataFrame, feature_cols: List[str], train_end_date: Optional[pd.Timestamp] = None) -> bool:
        """
        Train the model using historical data.

        Args:
            df: DataFrame with features
            feature_cols: List of feature column names
            train_end_date: Optional end date to prevent leakage

        Returns:
            True if training successful, False otherwise
        """
        if not _HAS_XGBOOST:
            print("XGBoost is not installed. Install xgboost to enable this model.")
            return False

        X, y = self.prepare_training_data(df, feature_cols, train_end_date=train_end_date)

        if len(X) < self.min_samples:
            print(f"Insufficient training samples: {len(X)} < {self.min_samples}")
            return False

        self.feature_cols = feature_cols
        self.model = xgb.XGBRegressor(**self.model_params)
        self.model.fit(X, y)

        self.is_trained = True
        return True

    def predict(self, df: pd.DataFrame) -> pd.Series:
        """
        Predict stock scores using trained model.

        Args:
            df: DataFrame with features

        Returns:
            Series of predicted scores
        """
        if not self.is_trained or self.model is None or not self.feature_cols:
            return pd.Series(0.0, index=df.index)

        X = df[self.feature_cols].fillna(0)
        preds = self.model.predict(X)
        return pd.Series(preds, index=df.index)


class WalkForwardOptimizer:
    """
    Walk-forward optimization for backtesting ML models.
    Trains on rolling window and tests on out-of-sample data.
    """

    def __init__(self, train_days: int = 120, test_days: int = 20, retrain_freq: int = 20):
        """
        Args:
            train_days: Number of days for training window
            test_days: Number of days for testing window
            retrain_freq: Retrain model every N days
        """
        self.train_days = train_days
        self.test_days = test_days
        self.retrain_freq = retrain_freq

    def generate_splits(self, dates: List) -> List[Tuple[List, List]]:
        """
        Generate train/test splits for walk-forward optimization.

        Args:
            dates: List of trading dates

        Returns:
            List of (train_dates, test_dates) tuples
        """
        splits = []
        dates = sorted(dates)

        start_idx = self.train_days
        while start_idx + self.test_days <= len(dates):
            train_dates = dates[start_idx - self.train_days:start_idx]
            test_dates = dates[start_idx:start_idx + self.test_days]
            splits.append((train_dates, test_dates))
            start_idx += self.retrain_freq

        return splits


def select_features(df: pd.DataFrame, max_features: int = 15) -> List[str]:
    """
    Select most important features based on availability and variance.

    Args:
        df: DataFrame with all features
        max_features: Maximum number of features to select

    Returns:
        List of selected feature names
    """
    # Priority features (known to be important)
    priority_features = [
        "sharpe_10", "sharpe_20", "ret_5", "ret_10", "momentum_5_20",
        "reversal_1", "vol_ratio_20", "turnover_ratio",
        "ma_5_slope", "ma_10_slope", "rsi_normalized",
        "vol_trend", "bb_position", "gap_reversal", "dist_from_ma20"
    ]

    # Filter to features that exist and have sufficient data
    available_features = []
    for feat in priority_features:
        if feat in df.columns:
            non_null_pct = df[feat].notna().mean()
            if non_null_pct > 0.5:  # At least 50% non-null
                available_features.append(feat)

    # Return up to max_features
    return available_features[:max_features]
