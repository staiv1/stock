"""
Risk Management Module

This module implements portfolio-level risk controls and position sizing.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional


class RiskManager:
    """
    Portfolio risk management system.
    Implements position sizing, exposure limits, and risk monitoring.
    """

    def __init__(
        self,
        max_position_size: float = 0.25,  # Max 25% per position
        max_sector_exposure: float = 0.40,  # Max 40% per sector
        max_portfolio_volatility: float = 0.30,  # Max 30% annualized vol
        max_correlation: float = 0.70,  # Max correlation between positions
        var_confidence: float = 0.95,  # VaR confidence level
    ):
        """
        Args:
            max_position_size: Maximum weight per position (0-1)
            max_sector_exposure: Maximum exposure per sector (0-1)
            max_portfolio_volatility: Maximum portfolio volatility (annualized)
            max_correlation: Maximum correlation between positions
            var_confidence: Confidence level for VaR calculation
        """
        self.max_position_size = max_position_size
        self.max_sector_exposure = max_sector_exposure
        self.max_portfolio_volatility = max_portfolio_volatility
        self.max_correlation = max_correlation
        self.var_confidence = var_confidence

    def calculate_position_sizes(
        self,
        candidates: List[str],
        scores: Dict[str, float],
        current_positions: Dict[str, dict],
        available_cash: float,
        total_portfolio_value: float,
        method: str = "score_weighted"
    ) -> Dict[str, float]:
        """
        Calculate optimal position sizes for new positions.

        Args:
            candidates: List of stock codes to potentially buy
            scores: Dict of stock code to score
            current_positions: Dict of current positions
            available_cash: Available cash for new positions
            total_portfolio_value: Total portfolio value
            method: Position sizing method ("equal", "score_weighted", "risk_parity")

        Returns:
            Dict of stock code to position size (in cash)
        """
        if not candidates or available_cash <= 0:
            return {}

        n_candidates = len(candidates)
        position_sizes = {}

        if method == "equal":
            # Equal weighting
            size_per_position = available_cash / n_candidates
            for code in candidates:
                position_sizes[code] = min(size_per_position, total_portfolio_value * self.max_position_size)

        elif method == "score_weighted":
            # Weight by score
            total_score = sum(max(scores.get(code, 0), 0) for code in candidates)
            if total_score > 0:
                for code in candidates:
                    score = max(scores.get(code, 0), 0)
                    weight = score / total_score
                    size = available_cash * weight
                    # Apply max position size constraint
                    max_size = total_portfolio_value * self.max_position_size
                    position_sizes[code] = min(size, max_size)
            else:
                # Fallback to equal weighting
                size_per_position = available_cash / n_candidates
                for code in candidates:
                    position_sizes[code] = min(size_per_position, total_portfolio_value * self.max_position_size)

        elif method == "risk_parity":
            # Risk parity (simplified - equal risk contribution)
            # In practice, would need volatility estimates for each stock
            size_per_position = available_cash / n_candidates
            for code in candidates:
                position_sizes[code] = min(size_per_position, total_portfolio_value * self.max_position_size)

        return position_sizes

    def check_position_limits(
        self,
        code: str,
        position_value: float,
        total_portfolio_value: float
    ) -> bool:
        """
        Check if a position violates size limits.

        Args:
            code: Stock code
            position_value: Value of the position
            total_portfolio_value: Total portfolio value

        Returns:
            True if position is within limits, False otherwise
        """
        if total_portfolio_value <= 0:
            return False

        position_weight = position_value / total_portfolio_value
        return position_weight <= self.max_position_size

    def calculate_portfolio_metrics(
        self,
        positions: Dict[str, dict],
        prices: Dict[str, float],
        returns_history: Optional[pd.DataFrame] = None
    ) -> Dict[str, float]:
        """
        Calculate portfolio-level risk metrics.

        Args:
            positions: Dict of positions {code: {shares, entry_price, ...}}
            prices: Dict of current prices {code: price}
            returns_history: DataFrame of historical returns (optional)

        Returns:
            Dict of risk metrics
        """
        metrics = {}

        if not positions:
            return {
                "portfolio_value": 0.0,
                "n_positions": 0,
                "concentration": 0.0,
                "estimated_volatility": 0.0,
            }

        # Calculate position values and weights
        position_values = {}
        for code, pos in positions.items():
            price = prices.get(code, pos.get("entry_price", 0))
            position_values[code] = pos["shares"] * price

        total_value = sum(position_values.values())
        weights = {code: val / total_value for code, val in position_values.items()} if total_value > 0 else {}

        # Basic metrics
        metrics["portfolio_value"] = total_value
        metrics["n_positions"] = len(positions)

        # Concentration (Herfindahl index)
        if weights:
            metrics["concentration"] = sum(w ** 2 for w in weights.values())
        else:
            metrics["concentration"] = 0.0

        # Estimated volatility (simplified - assumes equal correlation)
        if returns_history is not None and len(positions) > 0:
            # Calculate weighted average volatility
            avg_vol = 0.0
            for code, weight in weights.items():
                if code in returns_history.columns:
                    stock_vol = returns_history[code].std()
                    avg_vol += weight * stock_vol

            # Adjust for diversification (simplified)
            diversification_factor = np.sqrt(1 / len(positions))
            metrics["estimated_volatility"] = avg_vol * diversification_factor * np.sqrt(252)  # Annualized
        else:
            metrics["estimated_volatility"] = 0.0

        return metrics

    def calculate_var(
        self,
        portfolio_value: float,
        returns_history: pd.Series,
        horizon_days: int = 1
    ) -> float:
        """
        Calculate Value at Risk (VaR).

        Args:
            portfolio_value: Current portfolio value
            returns_history: Historical returns series
            horizon_days: VaR horizon in days

        Returns:
            VaR amount (positive number represents potential loss)
        """
        if len(returns_history) < 20:
            return 0.0

        # Historical VaR
        var_percentile = (1 - self.var_confidence) * 100
        var_return = np.percentile(returns_history.dropna(), var_percentile)

        # Scale to horizon
        var_return_scaled = var_return * np.sqrt(horizon_days)

        # Convert to dollar amount
        var_amount = abs(var_return_scaled * portfolio_value)

        return var_amount

    def should_reduce_risk(
        self,
        portfolio_metrics: Dict[str, float],
        recent_returns: pd.Series
    ) -> bool:
        """
        Determine if portfolio risk should be reduced.

        Args:
            portfolio_metrics: Dict of portfolio metrics
            recent_returns: Recent portfolio returns

        Returns:
            True if risk should be reduced, False otherwise
        """
        # Check volatility
        if portfolio_metrics.get("estimated_volatility", 0) > self.max_portfolio_volatility:
            return True

        # Check concentration
        if portfolio_metrics.get("concentration", 0) > 0.5:  # Very concentrated
            return True

        # Check recent drawdown
        if len(recent_returns) >= 5:
            recent_dd = (recent_returns.iloc[-5:].sum())
            if recent_dd < -0.10:  # 10% drawdown in 5 days
                return True

        return False


class DynamicStopLoss:
    """
    Dynamic stop loss system that adapts to market conditions.
    """

    def __init__(
        self,
        base_stop_loss: float = 0.08,
        atr_multiplier: float = 2.0,
        trailing_stop_activation: float = 0.05,
        trailing_stop_distance: float = 0.03
    ):
        """
        Args:
            base_stop_loss: Base stop loss percentage
            atr_multiplier: Multiplier for ATR-based stops
            trailing_stop_activation: Profit level to activate trailing stop
            trailing_stop_distance: Distance for trailing stop
        """
        self.base_stop_loss = base_stop_loss
        self.atr_multiplier = atr_multiplier
        self.trailing_stop_activation = trailing_stop_activation
        self.trailing_stop_distance = trailing_stop_distance

    def calculate_stop_price(
        self,
        entry_price: float,
        current_price: float,
        atr: Optional[float] = None,
        highest_price: Optional[float] = None
    ) -> float:
        """
        Calculate dynamic stop loss price.

        Args:
            entry_price: Entry price
            current_price: Current price
            atr: Average True Range (optional)
            highest_price: Highest price since entry (for trailing stop)

        Returns:
            Stop loss price
        """
        # Base stop loss
        base_stop = entry_price * (1 - self.base_stop_loss)

        # ATR-based stop (if available)
        if atr is not None and atr > 0:
            atr_stop = current_price - (self.atr_multiplier * atr)
            stop_price = max(base_stop, atr_stop)
        else:
            stop_price = base_stop

        # Trailing stop (if in profit)
        if highest_price is not None:
            profit_pct = (highest_price - entry_price) / entry_price
            if profit_pct >= self.trailing_stop_activation:
                trailing_stop = highest_price * (1 - self.trailing_stop_distance)
                stop_price = max(stop_price, trailing_stop)

        return stop_price

    def should_exit(
        self,
        entry_price: float,
        current_price: float,
        atr: Optional[float] = None,
        highest_price: Optional[float] = None
    ) -> bool:
        """
        Determine if position should be exited based on stop loss.

        Args:
            entry_price: Entry price
            current_price: Current price
            atr: Average True Range (optional)
            highest_price: Highest price since entry

        Returns:
            True if should exit, False otherwise
        """
        stop_price = self.calculate_stop_price(entry_price, current_price, atr, highest_price)
        return current_price <= stop_price
