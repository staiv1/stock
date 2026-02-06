# Quant MVP Project - Claude Context File

**Last Updated**: 2026-01-27
**Project Type**: A-share quantitative trading system (daily swing trading, 2-5 day holding period)

---

## Project Overview

This is a minimal viable product for A-share (Chinese stock market) quantitative trading with a focus on short-term swing trading strategies.

**Core Strategy**: Momentum-based stock selection with 2-5 day holding periods, managing up to 4 concurrent positions.

---

## Recent Results

**Before improvements**:
- Final value: 30,292 CNY
- Total return: -69.71%
- Max drawdown: -93.03%

**After improvements (Plan A)**:
- Final value: 204,043 CNY
- Total return: +104.04%
- Max drawdown: -78.3%

**Observation**: Moving from -70% loss to +104% profit is a huge improvement, but max drawdown remains high (-78.3%), so risk control still needs to be strengthened.

---

## Current Workstream

**Plan C (full refactor)**: In progress, focusing on a full factor library, XGBoost model, and stronger risk management. Risk management module implementation has started.

---

## Current Architecture

### Data Storage
- **Database**: SQLite (`data/stock.db`)
- **Tables**:
  - `meta_stock`: Stock metadata (code, name, industry, list_date, is_st flag)
  - `daily_bar`: Daily OHLCV data (open, high, low, close, volume, amount, pct_chg)
  - `adj_factor`: Adjustment factors for stock splits/dividends
  - `index_daily`: Index data (沪深300, 中证500, 上证指数)

### Data Sources (CURRENT - LIMITED)

#### 1. Tushare Pro (Primary - Paid)
- **File**: `scripts/fetch_daily.py`
- **API Token Required**: Set in `.env` as `TUSHARE_TOKEN`
- **Data Collected**:
  - Stock basic info (ts_code, name, industry, list_date)
  - Daily bars (OHLCV + pct_chg)
  - Adjustment factors
  - Index daily data (3 major indices)
- **Limitations**:
  - Requires paid subscription for full access
  - Rate limits apply
  - Only price/volume data, no fundamentals

#### 2. AkShare (Alternative - Free)
- **File**: `scripts/fetch_daily_free.py`
- **No API Key Required**
- **Data Collected**:
  - Daily OHLCV data via web scraping
  - Stock list from spot market data
- **Limitations**:
  - Less reliable (web scraping)
  - Slower (0.2s sleep between requests)
  - Limited to 300 stocks by default
  - No adjustment factors
  - No fundamental data

### Feature Engineering (`src/features.py`)

**Current Features** (Very Basic):
- `ret_3`, `ret_5`, `ret_10`: 3/5/10-day returns
- `vol_ma_5`: 5-day volume moving average
- `vol_ratio`: Current volume / 5-day MA
- `ma_5`, `ma_10`: 5/10-day price moving averages
- `ma_5_slope`, `ma_10_slope`: MA momentum indicators
- `score`: Weighted combination of above features

**Scoring Formula**:
```python
score = ret_3 + ret_5 + ret_10 + 0.2*vol_ratio + 0.5*ma_5_slope + 0.5*ma_10_slope
```

### Backtest Engine (`src/backtest.py`)

**Configuration**:
- Initial capital: 100,000 CNY
- Max positions: 4
- Stop loss: 10%
- Holding period: 2-5 days
- Commission: 0.03%
- Stamp tax: 0.1%
- Slippage: 5 bps

**Strategy Logic**:
1. Rank stocks by score daily
2. Buy top-ranked stocks (up to max_positions)
3. Exit if: stop loss hit, max hold reached, or stock drops out of top rankings after min hold
4. Rebalance daily

---

## CRITICAL ISSUES - Why Performance is Poor

### 1. **Extremely Limited Data Sources**

**Current State**: Only 2 data sources, both providing basic price/volume data

**Missing Critical Data Types**:

#### A. Fundamental Data
- ❌ Financial statements (income, balance sheet, cash flow)
- ❌ Financial ratios (P/E, P/B, ROE, debt ratios)
- ❌ Earnings data (EPS, earnings surprises)
- ❌ Analyst estimates and revisions
- ❌ Corporate actions (buybacks, dividends, M&A)

#### B. Market Microstructure
- ❌ Intraday tick data
- ❌ Order book depth (bid-ask spreads, liquidity)
- ❌ Large order flow / block trades
- ❌ Short interest data
- ❌ Institutional holdings

#### C. Alternative Data
- ❌ News sentiment analysis
- ❌ Social media sentiment (Weibo, forums)
- ❌ Search trends (Baidu index)
- ❌ Supply chain data
- ❌ Satellite imagery (for retail, manufacturing)
- ❌ App usage data
- ❌ Credit card transaction data

#### D. Cross-Sectional Data
- ❌ Industry/sector classifications (only basic industry field)
- ❌ Factor exposures (size, value, momentum, quality)
- ❌ Peer comparisons
- ❌ Market regime indicators

#### E. Risk Data
- ❌ Beta, volatility measures
- ❌ Correlation matrices
- ❌ VaR/CVaR calculations
- ❌ Stress test scenarios

### 2. **Overly Simplistic Features**

Current features are basic technical indicators that:
- Are widely known and likely arbitraged away
- Don't capture fundamental value
- Ignore market context and regime
- Have no predictive power validation

### 3. **No Data Quality Checks**

- No handling of suspended stocks
- No filtering for ST stocks (special treatment)
- No liquidity filters
- No outlier detection
- No missing data imputation strategy

---

## Recommended Data Source Expansions

### Tier 1: Essential Additions (High Priority)

#### 1. **Tushare Pro - Full Subscription**
Expand usage to include:
- Financial statements: `income`, `balancesheet`, `cashflow`
- Financial indicators: `fina_indicator` (ROE, ROA, margins, etc.)
- Daily basic: `daily_basic` (P/E, P/B, market cap, turnover)
- Money flow: `moneyflow` (institutional vs retail)
- Margin trading: `margin_detail` (short interest)
- Limit list: `limit_list` (stocks hitting daily limits)
- Top 10 holders: `top10_holders`, `top10_floatholders`

**Cost**: ~2000-5000 CNY/year for full access

#### 2. **JoinQuant (聚宽) Data API**
- More reliable than web scraping
- Good fundamental data coverage
- Factor library available
- **Cost**: ~3000 CNY/year

#### 3. **RiceQuant (米筐) Data**
- High-quality cleaned data
- Good for backtesting
- **Cost**: ~2000-4000 CNY/year

### Tier 2: Advanced Data (Medium Priority)

#### 4. **Wind (万得) Financial Terminal**
- Industry standard in China
- Comprehensive fundamental data
- Analyst estimates and ratings
- **Cost**: ~30,000+ CNY/year (expensive but comprehensive)

#### 5. **News & Sentiment Data**
- **Tushare Pro**: `news` table (basic news)
- **Third-party NLP APIs**:
  - Baidu NLP for sentiment analysis
  - Custom web scraping of financial news sites (eastmoney.com, sina finance)
  - Weibo API for social sentiment

#### 6. **Alternative Data Providers**
- **Baidu Index**: Search trend data
- **Tianyancha (天眼查)**: Corporate relationship data
- **Custom scrapers**: E-commerce data, job postings, etc.

### Tier 3: Specialized Data (Lower Priority)

#### 7. **High-Frequency Data**
- Tick-level data from exchanges
- Order book snapshots
- **Use case**: Microstructure analysis, execution optimization

#### 8. **Satellite/Geospatial Data**
- Parking lot traffic (retail analysis)
- Factory activity (manufacturing)
- **Providers**: Orbital Insight, SpaceKnow

---

## Recommended Implementation Plan

### Phase 1: Quick Wins (1-2 weeks)

1. **Expand Tushare Pro usage**
   - Add `daily_basic` for valuation metrics (P/E, P/B, market cap)
   - Add `moneyflow` for institutional flow
   - Add `fina_indicator` for key financial ratios
   - **Files to modify**: `scripts/fetch_daily.py`, `src/db.py`

2. **Improve feature engineering**
   - Add value factors (P/E, P/B percentiles)
   - Add quality factors (ROE, profit margins)
   - Add liquidity filters (turnover, market cap)
   - **Files to modify**: `src/features.py`

3. **Add data quality filters**
   - Filter out ST stocks
   - Filter out suspended stocks
   - Minimum liquidity requirements
   - **Files to modify**: `src/backtest.py`

### Phase 2: Fundamental Integration (2-4 weeks)

4. **Add financial statement data**
   - Create new tables for income, balance sheet, cash flow
   - Build quarterly update pipeline
   - **New files**: `scripts/fetch_fundamentals.py`

5. **Build factor library**
   - Implement standard factors (size, value, momentum, quality, volatility)
   - Factor neutralization and orthogonalization
   - **New files**: `src/factors.py`

6. **Enhance scoring model**
   - Multi-factor model instead of simple weighted sum
   - Machine learning model (XGBoost, LightGBM)
   - Cross-validation and walk-forward testing
   - **Files to modify**: `src/features.py`, `src/backtest.py`

### Phase 3: Alternative Data (4-8 weeks)

7. **News sentiment pipeline**
   - Scrape financial news
   - NLP sentiment analysis
   - Integrate into scoring model

8. **Social media sentiment**
   - Weibo/forum data collection
   - Sentiment scoring
   - Anomaly detection

9. **Custom alternative data**
   - Industry-specific data sources
   - Proprietary signals

---

## Code Structure

```
quant-mvp/
├── config.py                 # Configuration (DB path, index codes)
├── .env                      # API tokens (not committed)
├── requirements.txt          # Python dependencies
├── data/
│   └── stock.db             # SQLite database
├── src/
│   ├── env.py               # Environment variable loader
│   ├── db.py                # Database utilities
│   ├── features.py          # Feature engineering
│   └── backtest.py          # Backtesting engine
└── scripts/
    ├── init_db.py           # Initialize database schema
    ├── fetch_daily.py       # Fetch data via Tushare (paid)
    ├── fetch_daily_free.py  # Fetch data via AkShare (free)
    ├── refresh_meta.py      # Update stock metadata
    ├── refresh_meta_free.py # Update metadata (free)
    └── run_backtest.py      # Run backtest with config
```

---

## Quick Reference Commands

```bash
# Setup
pip install -r requirements.txt
python scripts/init_db.py

# Fetch data (Tushare - requires token)
python scripts/fetch_daily.py --start 20200101 --end 20241231

# Fetch data (AkShare - free, slower)
python scripts/fetch_daily_free.py --start 20200101 --end 20241231 --limit 300

# Run backtest
python scripts/run_backtest.py --capital 100000 --max_positions 4

# Refresh stock metadata
python scripts/refresh_meta.py
```

---

## Key Insights for Future Development

1. **Data is the bottleneck**: The current simple momentum strategy likely doesn't work because it's using only price/volume data that's been arbitraged away by thousands of other traders.

2. **Need multi-factor approach**: Single-factor strategies rarely work. Need to combine value, quality, momentum, and alternative signals.

3. **Chinese market specifics**:
   - A-shares have unique characteristics (retail-dominated, T+1 settlement, 10% daily limits)
   - Need to account for ST stocks, suspensions, and regulatory changes
   - Institutional vs retail flow is important signal

4. **Execution matters**: Current backtest assumes perfect execution. Real trading needs:
   - Better slippage modeling
   - Market impact estimation
   - Limit order simulation

5. **Risk management**: Current stop-loss is crude. Need:
   - Portfolio-level risk limits
   - Sector/industry exposure limits
   - Correlation-aware position sizing

---

## Next Steps to Improve Performance

**Immediate (This Week)**:
1. Add `daily_basic` data from Tushare (P/E, P/B, market cap, turnover)
2. Filter out ST stocks and low-liquidity stocks
3. Add value and quality factors to scoring

**Short-term (This Month)**:
4. Integrate financial statement data
5. Build proper factor library
6. Implement machine learning model for stock selection

**Medium-term (Next Quarter)**:
7. Add news sentiment analysis
8. Explore alternative data sources
9. Optimize execution and risk management

---

## Dependencies

```
tushare>=1.2.89      # Primary data source (paid)
akshare>=1.12.0      # Alternative free data source
pandas>=2.0.0        # Data manipulation
numpy>=1.24.0        # Numerical computing
```

**Recommended additions**:
```
scikit-learn         # Machine learning
xgboost / lightgbm   # Gradient boosting
statsmodels          # Statistical analysis
matplotlib / plotly  # Visualization
jieba                # Chinese text segmentation (for NLP)
```

---

## Contact & Resources

- Tushare Pro: https://tushare.pro/
- AkShare: https://akshare.akfamily.xyz/
- JoinQuant: https://www.joinquant.com/
- RiceQuant: https://www.ricequant.com/

---

*This context file should be updated as the project evolves.*
