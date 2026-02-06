# Quant MVP Research Context

This file is a quick-start context for continuing development and research.

## Current State

- Project: A-share quant MVP with backtest, factor library, ML (XGBoost), and risk management.
- Data source (free): AkShare daily history stored in `data/stock.db`.
- Backtest uses factors + composite score; XGBoost scoring can be enabled via config.
- Risk management: dynamic stop loss, correlation filter, VaR-based risk-off, drawdown-based block/exit.
- Frontend: local React (Vite) tuning dashboard + run history + trade analytics + signal research.
- API: local HTTP server for running backtests and saving history/default configs (SQLite).

## Key Files

- Backtest core: `src/backtest.py`
- Factor library: `src/factors.py`
- ML models: `src/ml_models.py`
- Risk management: `src/risk_management.py`
- API server: `scripts/api_server.py`
- AkShare fetch: `scripts/fetch_daily_free.py`
- Frontend: `frontend/src/App.jsx`, `frontend/src/styles.css`
- Database: `data/stock.db`

## How to Run

### API
```
python scripts/api_server.py
```

### Frontend
```
cd frontend
npm install
npm run dev
```

Open: `http://localhost:5173`

## API Endpoints

- `POST /api/run`: run backtest with config JSON
- `POST /api/default`: save default config
- `GET /api/default`: load default config
- `GET /api/runs`: last 50 runs (SQLite)
- `POST /api/signals`: latest-day candidate list (research only)

## Saved Data (SQLite)

`data/stock.db` tables:
- `daily_bar` + `meta_stock` + `adj_factor` + `index_daily`
- `backtest_runs` (history)
- `backtest_default` (default config)

## Default Config (Current)

XGBoost training defaults (aggressive-ish):
```
ml_train_days=120
ml_retrain_freq=10
ml_min_samples=500
```

Other defaults live in:
- `src/backtest.py` (BacktestConfig)
- `frontend/src/App.jsx` (defaultConfig)

## Notes / Known Issues

- AkShare spot API can be flaky; `fetch_daily_free.py` uses retry but may timeout.
- `fetch_daily_free.py` normalized to Chinese column names; uses `--limit 0` for full list.
- Trade log includes final liquidation at backtest end to avoid empty trades.
- API now coerces config types and returns `applied_config` for debugging.

## Research Workflow

1) Update data:
```
python scripts/fetch_daily_free.py --start 20240101 --end 20260203 --limit 0 --sleep 0.2
```
2) Start API + frontend.
3) Use frontend:
   - Run backtest
   - Inspect charts and trade analytics
   - Save defaults / load history
   - Generate research signals

## Next Ideas

- Add parameter sweep + compare multiple runs.
- Improve factor set with fundamentals / money flow if data available.
- Add portfolio-level metrics (Sharpe, Sortino, CAGR).
- Add export: CSV of trade log / equity curve.
