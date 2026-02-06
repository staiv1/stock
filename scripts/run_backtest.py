import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.backtest import BacktestConfig, run_backtest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--capital", type=float, default=100000)
    parser.add_argument("--max_positions", type=int, default=4)
    parser.add_argument("--stop_loss", type=float, default=0.10)
    parser.add_argument("--min_hold", type=int, default=2)
    parser.add_argument("--max_hold", type=int, default=5)
    parser.add_argument("--commission", type=float, default=0.0003)
    parser.add_argument("--stamp_tax", type=float, default=0.001)
    parser.add_argument("--slippage_bps", type=float, default=5.0)
    parser.add_argument("--model_type", type=str, default="composite", choices=["composite", "xgboost"])
    args = parser.parse_args()

    cfg = BacktestConfig(
        initial_capital=args.capital,
        max_positions=args.max_positions,
        stop_loss=args.stop_loss,
        min_hold=args.min_hold,
        max_hold=args.max_hold,
        commission_rate=args.commission,
        stamp_tax=args.stamp_tax,
        slippage_bps=args.slippage_bps,
        model_type=args.model_type,
    )

    results, stats, _ = run_backtest(cfg)

    print("final_value:", round(stats["final_value"], 2))
    print("total_return_pct:", round(stats["total_return_pct"], 2))
    print("max_drawdown_pct:", round(stats["max_drawdown_pct"], 2))


if __name__ == "__main__":
    main()
