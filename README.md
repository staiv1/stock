A-share quant MVP (daily swing, 2-5 days)

Quick start
- Create a virtualenv and install deps: pip install -r requirements.txt
- Set TUSHARE_TOKEN in .env
- Initialize the database: python scripts/init_db.py
- Fetch daily data: python scripts/fetch_daily.py --start 20200101 --end 20241231

Notes
- This project stores data in SQLite at data/stock.db
- Keep .env private (do not commit)
