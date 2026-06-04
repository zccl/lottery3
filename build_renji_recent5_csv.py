#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import datetime as dt
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup


USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125 Safari/537.36"
)
TRADE_RJ_URL = "https://trade.500.com/rj/?expect={issue}"

OUTPUT_COLUMNS = [
    "期号",
    "场次",
    "比赛日期",
    "主队",
    "客队",
    "比赛结果",
    "平均主胜",
    "平均平局",
    "平均客胜",
    "总投注额",
    "总中奖数",
    "每笔奖金",
]


def clean_text(value: object) -> str:
    text = "" if value is None else str(value)
    return re.sub(r"\s+", " ", text).strip()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def fetch_500_html(session: requests.Session, issue: str, cache_dir: Path, delay: float) -> str:
    cache_path = cache_dir / "trade500_rj" / f"{issue}.html"
    if cache_path.exists():
        return cache_path.read_text(encoding="utf-8", errors="ignore")

    url = TRADE_RJ_URL.format(issue=issue)
    for attempt in range(1, 5):
        try:
            response = session.get(url, timeout=35)
            response.raise_for_status()
            break
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(delay + attempt * 1.5)
    html = response.content.decode("gbk", errors="ignore")
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(html, encoding="utf-8")
    if delay > 0:
        time.sleep(delay)
    return html


def infer_match_datetime(draw_date_text: str, mmdd_hhmm: str) -> str:
    if not draw_date_text or not mmdd_hhmm:
        return ""
    match = re.search(r"(\d{2})-(\d{2})\s+(\d{2}:\d{2})", mmdd_hhmm)
    if not match:
        return ""

    draw_date = dt.date.fromisoformat(draw_date_text)
    month = int(match.group(1))
    day = int(match.group(2))
    time_text = match.group(3)

    candidates = []
    for year in (draw_date.year - 1, draw_date.year, draw_date.year + 1):
        try:
            candidate = dt.date(year, month, day)
        except ValueError:
            continue
        candidates.append(candidate)

    # Football pool matches usually finish shortly before the draw date. Pick the
    # nearest plausible date, while still handling New Year crossovers.
    candidates.sort(key=lambda item: (abs((draw_date - item).days), item))
    best = candidates[0] if candidates else draw_date
    return f"{best.isoformat()} {time_text}"


def parse_500_issue(html: str, draw_date: str) -> dict[str, dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    parsed: dict[str, dict[str, str]] = {}

    for tr in soup.select("tr.bet-tb-tr"):
        match_no = clean_text(tr.select_one(".td-no").get_text(" ", strip=True) if tr.select_one(".td-no") else "")
        if not match_no:
            continue

        odds = [item.strip() for item in (tr.get("data-bjpl") or "").split(",")]
        if len(odds) != 3 or any(item == "-" for item in odds):
            spans = tr.select(".td-pei span")
            odds = [clean_text(span.get_text(" ", strip=True)) for span in spans[:3]]
        odds = [item if re.match(r"^\d+(?:\.\d+)?$", item) else "" for item in odds[:3]]
        while len(odds) < 3:
            odds.append("")

        home_el = tr.select_one(".team-l a.team-l")
        away_el = tr.select_one(".team-r a.team-r")
        date_el = tr.select_one(".td-endtime")
        score_el = tr.select_one(".team-vs")

        parsed[str(int(match_no))] = {
            "比赛日期": infer_match_datetime(draw_date, clean_text(date_el.get_text(" ", strip=True) if date_el else "")),
            "主队": clean_text(home_el.get_text(" ", strip=True) if home_el else ""),
            "客队": clean_text(away_el.get_text(" ", strip=True) if away_el else ""),
            "比分": clean_text(score_el.get_text(" ", strip=True) if score_el else ""),
            "平均主胜": odds[0],
            "平均平局": odds[1],
            "平均客胜": odds[2],
        }

    return parsed


def build_rows(
    issues_path: Path,
    matches_path: Path,
    output_path: Path,
    cache_dir: Path,
    delay: float,
) -> tuple[int, int, int]:
    issues = {row["issue"]: row for row in read_csv(issues_path)}
    matches = read_csv(matches_path)
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    trade500_by_issue: dict[str, dict[str, dict[str, str]]] = {}
    for index, issue in enumerate(sorted(issues), start=1):
        issue_row = issues[issue]
        html = fetch_500_html(session, issue, cache_dir, delay)
        trade500_by_issue[issue] = parse_500_issue(html, issue_row.get("draw_date", ""))
        if index % 25 == 0 or index == len(issues):
            print(f"500 trade pages {index}/{len(issues)}")

    output_rows: list[dict[str, str]] = []
    odds_filled = 0
    date_filled = 0
    for match in matches:
        issue = match["issue"]
        issue_row = issues.get(issue, {})
        match_no = str(int(match["match_no"]))
        trade_row = trade500_by_issue.get(issue, {}).get(match_no, {})

        avg_win = trade_row.get("平均主胜") or match.get("avg_win_odds", "")
        avg_draw = trade_row.get("平均平局") or match.get("avg_draw_odds", "")
        avg_loss = trade_row.get("平均客胜") or match.get("avg_loss_odds", "")
        match_date = trade_row.get("比赛日期") or match.get("draw_date", "")
        if avg_win and avg_draw and avg_loss:
            odds_filled += 1
        if match_date and " " in match_date:
            date_filled += 1

        result_code = issue_row.get("result_code", "")
        result = result_code[int(match_no) - 1] if len(result_code) >= int(match_no) else match.get("result", "")

        output_rows.append(
            {
                "期号": issue,
                "场次": match_no,
                "比赛日期": match_date,
                "主队": trade_row.get("主队") or match.get("home_team", ""),
                "客队": trade_row.get("客队") or match.get("away_team", ""),
                "比赛结果": result,
                "平均主胜": avg_win,
                "平均平局": avg_draw,
                "平均客胜": avg_loss,
                "总投注额": issue_row.get("renji_sales_yuan", ""),
                "总中奖数": issue_row.get("renji_winning_bets", ""),
                "每笔奖金": issue_row.get("renji_prize_per_bet_yuan", ""),
            }
        )

    output_rows.sort(key=lambda row: (row["比赛日期"], int(row["期号"]), int(row["场次"])))
    write_csv(output_path, output_rows)
    return len(output_rows), odds_filled, date_filled


def main() -> int:
    parser = argparse.ArgumentParser(description="Build one recent-five-year Renjiu CSV.")
    parser.add_argument("--issues", type=Path, default=Path("data") / "renji_issues.csv")
    parser.add_argument("--matches", type=Path, default=Path("data") / "renji_matches.csv")
    parser.add_argument("--output", type=Path, default=Path("data") / "renji_recent5_combined.csv")
    parser.add_argument("--cache-dir", type=Path, default=Path(".cache") / "renji_pages")
    parser.add_argument("--delay", type=float, default=0.12)
    args = parser.parse_args()

    row_count, odds_filled, date_filled = build_rows(
        args.issues,
        args.matches,
        args.output,
        args.cache_dir,
        args.delay,
    )
    print(f"Wrote {args.output} ({row_count} rows)")
    print(f"Rows with average odds: {odds_filled}")
    print(f"Rows with match datetime: {date_filled}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
