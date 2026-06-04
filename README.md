# Renjiu data scraper

This workspace contains a Python ETL script for collecting Sports Lottery Renjiu
data into backtest-friendly CSV files.

## Install

```powershell
python -m pip install -r requirements.txt
```

## Run

```powershell
python scrape_renji.py --start-year 2021 --end-year 2026
```

Outputs are written to `data/`:

- `renji_issues.csv`: one row per issue, including Renjiu single-bet prize.
- `renji_matches.csv`: one row per match, including teams, result, score, and
  initial odds columns.
- `data_dictionary.csv`: field descriptions.

The script caches source HTML under `.cache/renji_pages/` so reruns do not
redownload pages that were already fetched.

## Odds merge

If you have initial odds from another provider, save them as CSV with at least:

```csv
issue,match_no,initial_win_odds,initial_draw_odds,initial_loss_odds,odds_source
25106,1,1.80,3.40,4.20,provider-name
```

Then run:

```powershell
python scrape_renji.py --start-year 2021 --end-year 2026 --odds-csv odds.csv
```

