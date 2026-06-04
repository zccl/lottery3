#!/usr/bin/env python3
"""
Collect Renjiu historical data into backtest-friendly CSV files.

Primary source:
  Eastmoney lottery history/detail pages for issue metadata, teams, results,
  sales, winning bets, and single-bet prize.

Optional source:
  Sina odds-summary pages can be merged through --sina-url-map when available.
  The script leaves odds columns blank instead of guessing when no odds page is
  known for an issue.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
from io import StringIO
import re
import time
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup


HISTORY_URL = "https://caipiao.eastmoney.com/Result/History/sfc?page={page}"
DETAIL_URL = "https://caipiao.eastmoney.com/Result/Category/sfc?type=sfc&id={issue}"
SEARCH_DETAIL_URL = "https://caipiao.eastmoney.com/Result/SearchDetail/sfc?id={issue}"
DEFAULT_OUTPUT_DIR = Path("data")
DEFAULT_CACHE_DIR = Path(".cache") / "renji_pages"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125 Safari/537.36"
)


ISSUE_COLUMNS = [
    "issue",
    "draw_date",
    "weekday",
    "result_code",
    "sfc_pool_yuan",
    "sfc_sales_yuan",
    "renji_sales_yuan",
    "sfc_first_bets",
    "sfc_first_prize_yuan",
    "sfc_second_bets",
    "sfc_second_prize_yuan",
    "renji_winning_bets",
    "renji_prize_per_bet_yuan",
    "sfc_total_prize_yuan",
    "renji_total_prize_yuan",
    "source_url",
    "parse_status",
    "parse_note",
]

MATCH_COLUMNS = [
    "issue",
    "draw_date",
    "match_no",
    "home_team",
    "away_team",
    "result",
    "initial_win_pct",
    "initial_draw_pct",
    "initial_loss_pct",
    "live_win_pct",
    "live_draw_pct",
    "live_loss_pct",
    "avg_win_odds",
    "avg_draw_odds",
    "avg_loss_odds",
    "max_win_odds",
    "max_draw_odds",
    "max_loss_odds",
    "min_win_odds",
    "min_draw_odds",
    "min_loss_odds",
    "odds_source_url",
    "source_url",
]


@dataclass
class IssueRecord:
    issue: str
    draw_date: str
    weekday: str
    result_code: str
    sfc_pool_yuan: str
    sfc_sales_yuan: str
    renji_sales_yuan: str
    sfc_first_bets: str
    sfc_first_prize_yuan: str
    sfc_second_bets: str
    sfc_second_prize_yuan: str
    renji_winning_bets: str
    renji_prize_per_bet_yuan: str
    sfc_total_prize_yuan: str
    renji_total_prize_yuan: str
    source_url: str
    parse_status: str = "ok"
    parse_note: str = ""


def clean_text(value: object) -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def number_text(value: object) -> str:
    text = clean_text(value).replace(",", "")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    return match.group(0) if match else ""


def amount_to_yuan(value: object) -> str:
    text = clean_text(value).replace(",", "")
    if not text or text == "-":
        return ""
    match = re.search(r"(-?\d+(?:\.\d+)?)", text)
    if not match:
        return ""
    amount = float(match.group(1))
    if "亿" in text:
        amount *= 100_000_000
    elif "万" in text:
        amount *= 10_000
    if amount.is_integer():
        return str(int(amount))
    return f"{amount:.2f}".rstrip("0").rstrip(".")


def parse_date_cell(text: str) -> tuple[str, str]:
    date_match = re.search(r"\d{4}-\d{2}-\d{2}", text)
    weekday_match = re.search(r"星期[一二三四五六日天]", text)
    return (
        date_match.group(0) if date_match else "",
        weekday_match.group(0) if weekday_match else "",
    )


def fetch_html(session: requests.Session, url: str, cache_path: Path, delay: float) -> str:
    if cache_path.exists():
        return cache_path.read_text(encoding="utf-8", errors="ignore")

    last_error: Exception | None = None
    for attempt in range(1, 5):
        try:
            response = session.get(url, timeout=35)
            response.raise_for_status()
            break
        except requests.RequestException as exc:
            last_error = exc
            if attempt == 4:
                raise
            time.sleep(delay + attempt * 1.5)
    else:
        raise RuntimeError(f"Unable to fetch {url}") from last_error

    response.encoding = "utf-8"
    html = response.text
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(html, encoding="utf-8")
    if delay > 0:
        time.sleep(delay)
    return html


def parse_history_page(html: str) -> tuple[list[IssueRecord], int | None]:
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("table.table-history")
    if not table:
        return [], None

    issues: list[IssueRecord] = []
    for tr in table.select("tbody tr"):
        cells = [clean_text(td.get_text(" ", strip=True)) for td in tr.select("td")]
        if len(cells) < 15:
            continue
        issue = number_text(cells[0])
        if not issue:
            continue
        draw_date, weekday = parse_date_cell(cells[1])
        source_url = DETAIL_URL.format(issue=issue)
        issues.append(
            IssueRecord(
                issue=issue,
                draw_date=draw_date,
                weekday=weekday,
                result_code=cells[3].replace(" ", ""),
                sfc_pool_yuan=amount_to_yuan(cells[4]),
                sfc_sales_yuan=amount_to_yuan(cells[5]),
                renji_sales_yuan=amount_to_yuan(cells[6]),
                sfc_first_bets=number_text(cells[7]),
                sfc_first_prize_yuan=amount_to_yuan(cells[8]),
                sfc_second_bets=number_text(cells[9]),
                sfc_second_prize_yuan=amount_to_yuan(cells[10]),
                renji_winning_bets=number_text(cells[11]),
                renji_prize_per_bet_yuan=amount_to_yuan(cells[12]),
                sfc_total_prize_yuan=amount_to_yuan(cells[13]),
                renji_total_prize_yuan=amount_to_yuan(cells[14]),
                source_url=source_url,
            )
        )

    max_page = None
    page_inputs = soup.select("input[data-maxpage]")
    if page_inputs:
        raw = page_inputs[0].get("data-maxpage")
        max_page = int(raw) if raw and raw.isdigit() else None
    return issues, max_page


def parse_detail_matches(html: str, issue: str, draw_date: str, source_url: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    panel = soup.find("div", id=issue)
    if not panel:
        return []

    teams = panel.select(".lottery-fb-team.sfc")
    result_cells = [clean_text(td.get_text(" ", strip=True)) for td in panel.select("table td")]
    results = [cell for cell in result_cells if cell in {"3", "1", "0", "*", "-"}][:14]

    rows: list[dict[str, str]] = []
    for idx, team in enumerate(teams, start=1):
        home_el = team.select_one(".lottery-fb-home")
        away_el = team.select_one(".lottery-fb-guest")
        if not home_el or not away_el:
            continue
        rows.append(
            {
                "issue": issue,
                "draw_date": draw_date,
                "match_no": str(idx),
                "home_team": clean_text(home_el.get_text(" ", strip=True)),
                "away_team": clean_text(away_el.get_text(" ", strip=True)),
                "result": results[idx - 1] if idx <= len(results) else "",
                "initial_win_pct": "",
                "initial_draw_pct": "",
                "initial_loss_pct": "",
                "live_win_pct": "",
                "live_draw_pct": "",
                "live_loss_pct": "",
                "avg_win_odds": "",
                "avg_draw_odds": "",
                "avg_loss_odds": "",
                "max_win_odds": "",
                "max_draw_odds": "",
                "max_loss_odds": "",
                "min_win_odds": "",
                "min_draw_odds": "",
                "min_loss_odds": "",
                "odds_source_url": "",
                "source_url": source_url,
            }
        )
    return rows


def read_sina_url_map(path: Path | None) -> dict[str, str]:
    if not path:
        return {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return {
            clean_text(row.get("issue")): clean_text(row.get("url"))
            for row in csv.DictReader(handle)
            if clean_text(row.get("issue")) and clean_text(row.get("url"))
        }


def parse_sina_odds(html: str, source_url: str) -> dict[str, dict[str, str]]:
    tables = pd.read_html(StringIO(html))
    if not tables:
        return {}
    table = tables[-1].fillna("")
    rows: dict[str, dict[str, str]] = {}
    current_match = ""
    current_no = ""

    for _, raw_row in table.iterrows():
        values = [clean_text(v) for v in raw_row.tolist()]
        first = values[0]
        if first:
            match = re.match(r"^(\d+)\s+(.+?)\s+vs\s+(.+)$", first)
            if match:
                current_no = match.group(1)
                current_match = first
                rows.setdefault(current_no, {"match_label": current_match, "odds_source_url": source_url})

        if not current_no or len(values) < 11:
            continue
        kind = values[1]
        target = rows.setdefault(current_no, {"match_label": current_match, "odds_source_url": source_url})
        if kind == "欧洲投注初盘":
            target["initial_win_pct"] = values[2]
            target["initial_draw_pct"] = values[5]
            target["initial_loss_pct"] = values[8]
        elif kind == "欧洲投注火线":
            target["live_win_pct"] = values[2]
            target["live_draw_pct"] = values[5]
            target["live_loss_pct"] = values[8]
        elif kind == "欧赔总汇" and re.match(r"^\d", values[2]):
            target["avg_win_odds"] = values[2]
            target["avg_draw_odds"] = values[3]
            target["avg_loss_odds"] = values[4]
            target["max_win_odds"] = values[5]
            target["max_draw_odds"] = values[6]
            target["max_loss_odds"] = values[7]
            target["min_win_odds"] = values[8]
            target["min_draw_odds"] = values[9]
            target["min_loss_odds"] = values[10]
    return rows


def merge_sina_odds(
    session: requests.Session,
    matches: list[dict[str, str]],
    issue_to_url: dict[str, str],
    cache_dir: Path,
    delay: float,
) -> None:
    by_issue: dict[str, list[dict[str, str]]] = {}
    for row in matches:
        by_issue.setdefault(row["issue"], []).append(row)

    for issue, url in issue_to_url.items():
        if issue not in by_issue:
            continue
        html = fetch_html(session, url, cache_dir / "sina" / f"{issue}.html", delay)
        odds_by_match = parse_sina_odds(html, url)
        for row in by_issue[issue]:
            odds = odds_by_match.get(row["match_no"])
            if not odds:
                continue
            for col in MATCH_COLUMNS:
                if col in odds and odds[col]:
                    row[col] = odds[col]


def write_csv(path: Path, columns: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build_data_dictionary(output_dir: Path) -> None:
    rows = [
        ("renji_issues.csv", "issue", "期号"),
        ("renji_issues.csv", "draw_date", "开奖日期"),
        ("renji_issues.csv", "result_code", "14场开奖结果字符串，3=主胜，1=平，0=主负，*=取消/特殊"),
        ("renji_issues.csv", "renji_sales_yuan", "任选9场投注金额，单位元"),
        ("renji_issues.csv", "renji_winning_bets", "任选9场中奖注数"),
        ("renji_issues.csv", "renji_prize_per_bet_yuan", "任选9场单注奖金，单位元"),
        ("renji_matches.csv", "match_no", "期内场次序号，1-14"),
        ("renji_matches.csv", "home_team", "主队"),
        ("renji_matches.csv", "away_team", "客队"),
        ("renji_matches.csv", "result", "单场赛果，3=主胜，1=平，0=主负，*=取消/特殊"),
        ("renji_matches.csv", "initial_*_pct", "新浪欧洲投注初盘比例，可用 --sina-url-map 补充"),
        ("renji_matches.csv", "avg_*_odds", "新浪欧赔总汇平均赔率，可用 --sina-url-map 补充"),
        ("renji_matches.csv", "max_*_odds", "新浪欧赔总汇最高赔率，可用 --sina-url-map 补充"),
        ("renji_matches.csv", "min_*_odds", "新浪欧赔总汇最低赔率，可用 --sina-url-map 补充"),
    ]
    write_csv(
        output_dir / "data_dictionary.csv",
        ["file", "field", "description"],
        [{"file": file, "field": field, "description": desc} for file, field, desc in rows],
    )


def issue_in_range(issue: IssueRecord, start_date: dt.date, end_date: dt.date) -> bool:
    if not issue.draw_date:
        return False
    try:
        draw_date = dt.date.fromisoformat(issue.draw_date)
    except ValueError:
        return False
    return start_date <= draw_date <= end_date


def main() -> int:
    today = dt.date.today()
    parser = argparse.ArgumentParser(description="Scrape Renjiu issue/match data into CSV files.")
    parser.add_argument("--start-date", default=today.replace(year=today.year - 5).isoformat())
    parser.add_argument("--end-date", default=today.isoformat())
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--delay", type=float, default=0.12, help="Delay between network requests.")
    parser.add_argument("--max-history-pages", type=int, help="Optional cap for debugging.")
    parser.add_argument("--limit-issues", type=int, help="Optional cap for debugging.")
    parser.add_argument(
        "--sina-url-map",
        type=Path,
        help="Optional CSV with issue,url columns for Sina odds-summary pages.",
    )
    args = parser.parse_args()

    start_date = dt.date.fromisoformat(args.start_date)
    end_date = dt.date.fromisoformat(args.end_date)

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    all_issues: list[IssueRecord] = []
    max_page = args.max_history_pages or 1
    page = 1
    while page <= max_page:
        url = HISTORY_URL.format(page=page)
        html = fetch_html(session, url, args.cache_dir / "eastmoney_history" / f"page_{page}.html", args.delay)
        page_issues, detected_max_page = parse_history_page(html)
        if page == 1 and detected_max_page and not args.max_history_pages:
            max_page = detected_max_page
        all_issues.extend(page_issues)
        print(f"History page {page}/{max_page}: total issues seen {len(all_issues)}")
        page += 1

    issues = [issue for issue in all_issues if issue_in_range(issue, start_date, end_date)]
    issues.sort(key=lambda item: (item.draw_date, int(item.issue)))
    if args.limit_issues:
        issues = issues[: args.limit_issues]

    issue_rows = [issue.__dict__ for issue in issues]
    match_rows: list[dict[str, str]] = []
    for idx, issue in enumerate(issues, start=1):
        detail_url = SEARCH_DETAIL_URL.format(issue=issue.issue)
        html = fetch_html(
            session,
            detail_url,
            args.cache_dir / "eastmoney_detail" / f"{issue.issue}.html",
            args.delay,
        )
        rows = parse_detail_matches(html, issue.issue, issue.draw_date, detail_url)
        if not rows:
            issue.parse_status = "partial"
            issue.parse_note = "No match detail parsed"
        match_rows.extend(rows)
        print(f"Detail {idx}/{len(issues)} issue {issue.issue}: {len(rows)} matches")

    # Refresh issue rows after possible parse-status updates.
    issue_rows = [issue.__dict__ for issue in issues]
    merge_sina_odds(
        session,
        match_rows,
        read_sina_url_map(args.sina_url_map),
        args.cache_dir,
        args.delay,
    )

    write_csv(args.output_dir / "renji_issues.csv", ISSUE_COLUMNS, issue_rows)
    write_csv(args.output_dir / "renji_matches.csv", MATCH_COLUMNS, match_rows)
    build_data_dictionary(args.output_dir)
    print(f"Wrote {args.output_dir / 'renji_issues.csv'} ({len(issue_rows)} rows)")
    print(f"Wrote {args.output_dir / 'renji_matches.csv'} ({len(match_rows)} rows)")
    print(f"Wrote {args.output_dir / 'data_dictionary.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
