#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd


OUTCOMES = ("3", "1", "0")
ODD_COLUMNS = {"3": "odd_win", "1": "odd_draw", "0": "odd_loss"}
COMBINED_COLUMNS = [
    "issue",
    "match_no",
    "match_datetime",
    "home_team",
    "away_team",
    "result",
    "odd_win",
    "odd_draw",
    "odd_loss",
    "sales_yuan",
    "historical_winners",
    "historical_prize",
]


@dataclass(frozen=True)
class Strategy:
    name: str
    selector: str
    selected_count: int
    outcome_policy: str
    outcome_param: str
    filter_name: str
    filter_func: Callable[[pd.DataFrame], pd.Series]
    max_issue_stake: int | None = None


def read_combined(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8-sig")
    if len(df.columns) != len(COMBINED_COLUMNS):
        raise ValueError(f"Unexpected column count in {path}: {len(df.columns)}")
    df = df.copy()
    df.columns = COMBINED_COLUMNS
    df["issue"] = df["issue"].astype(int)
    df["match_no"] = df["match_no"].astype(int)
    df["result"] = df["result"].astype(str).str.strip()
    for col in ("odd_win", "odd_draw", "odd_loss", "sales_yuan", "historical_winners", "historical_prize"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def read_issues(path: Path | None, combined: pd.DataFrame) -> pd.DataFrame:
    base = (
        combined.groupby("issue", as_index=False)
        .agg(
            draw_date=("match_datetime", "min"),
            sales_yuan=("sales_yuan", "first"),
            historical_winners=("historical_winners", "first"),
            historical_prize=("historical_prize", "first"),
        )
        .sort_values("issue")
    )
    if path and path.exists():
        issues = pd.read_csv(path, encoding="utf-8-sig")
        keep = [
            "issue",
            "draw_date",
            "renji_sales_yuan",
            "renji_winning_bets",
            "renji_prize_per_bet_yuan",
            "renji_total_prize_yuan",
        ]
        issues = issues[[col for col in keep if col in issues.columns]].copy()
        issues["issue"] = issues["issue"].astype(int)
        issues = issues.rename(
            columns={
                "renji_sales_yuan": "sales_yuan_issue",
                "renji_winning_bets": "historical_winners_issue",
                "renji_prize_per_bet_yuan": "historical_prize_issue",
                "renji_total_prize_yuan": "historical_pool_yuan",
            }
        )
        base = base.merge(issues, on="issue", how="left", suffixes=("", "_issue_date"))
        for left, right in (
            ("sales_yuan", "sales_yuan_issue"),
            ("historical_winners", "historical_winners_issue"),
            ("historical_prize", "historical_prize_issue"),
        ):
            if right in base:
                base[left] = base[right].combine_first(base[left])
        if "draw_date_issue_date" in base:
            base["draw_date"] = base["draw_date_issue_date"].combine_first(base["draw_date"])
    if "historical_pool_yuan" not in base:
        base["historical_pool_yuan"] = pd.NA
    base["historical_pool_yuan"] = pd.to_numeric(base["historical_pool_yuan"], errors="coerce")
    fallback_pool = base["historical_winners"].fillna(0) * base["historical_prize"].fillna(0)
    sales_pool = base["sales_yuan"].fillna(0) * 0.64
    base["base_pool_yuan"] = base["historical_pool_yuan"].where(base["historical_pool_yuan"] > 0, fallback_pool)
    base["base_pool_yuan"] = pd.to_numeric(base["base_pool_yuan"], errors="coerce").fillna(0).astype(float)
    base["base_pool_yuan"] = base["base_pool_yuan"].where(base["base_pool_yuan"] > 0, sales_pool)
    base["historical_winners"] = base["historical_winners"].fillna(0)
    base["historical_prize"] = base["historical_prize"].fillna(0)
    return base.sort_values("issue").reset_index(drop=True)


def add_match_features(matches: pd.DataFrame) -> pd.DataFrame:
    df = matches.copy()
    inv = pd.DataFrame({outcome: 1.0 / df[col] for outcome, col in ODD_COLUMNS.items()})
    inv_sum = inv.sum(axis=1)
    for outcome in OUTCOMES:
        df[f"p_{outcome}"] = inv[outcome] / inv_sum
    probs = df[[f"p_{outcome}" for outcome in OUTCOMES]]
    sorted_probs = probs.apply(lambda row: sorted(row, reverse=True), axis=1, result_type="expand")
    df["fav_prob"] = sorted_probs[0]
    df["second_prob"] = sorted_probs[1]
    df["long_prob"] = sorted_probs[2]
    df["prob_gap"] = df["fav_prob"] - df["second_prob"]
    df["entropy"] = -sum(df[f"p_{outcome}"] * df[f"p_{outcome}"].map(lambda x: math.log(max(x, 1e-12))) for outcome in OUTCOMES)
    df["fav_outcome"] = probs.idxmax(axis=1).str.removeprefix("p_")
    df["second_outcome"] = probs.apply(lambda row: row.sort_values(ascending=False).index[1].replace("p_", ""), axis=1)
    df["long_outcome"] = probs.idxmin(axis=1).str.removeprefix("p_")
    df["fav_odds"] = df.apply(lambda row: row[ODD_COLUMNS[row["fav_outcome"]]], axis=1)
    df["draw_rank"] = probs.rank(axis=1, ascending=False, method="first")["p_1"]
    return df


def add_issue_features(matches: pd.DataFrame, issues: pd.DataFrame) -> pd.DataFrame:
    grouped = (
        matches.groupby("issue")
        .agg(
            avg_fav_odds=("fav_odds", "mean"),
            max_fav_odds=("fav_odds", "max"),
            avg_entropy=("entropy", "mean"),
            avg_gap=("prob_gap", "mean"),
            hard_count=("fav_odds", lambda x: int((x >= 2.0).sum())),
            open_count=("fav_odds", lambda x: int((x >= 1.75).sum())),
            easy_count=("fav_odds", lambda x: int((x <= 1.35).sum())),
            draw_top2_count=("draw_rank", lambda x: int((x <= 2).sum())),
        )
        .reset_index()
    )
    issue_df = issues.merge(grouped, on="issue", how="left").sort_values("issue")
    issue_df["prev5_prize_avg"] = issue_df["historical_prize"].shift(1).rolling(5, min_periods=1).mean()
    issue_df["prev5_winners_avg"] = issue_df["historical_winners"].shift(1).rolling(5, min_periods=1).mean()
    issue_df["prev5_sales_avg"] = issue_df["sales_yuan"].shift(1).rolling(5, min_periods=1).mean()
    issue_df["year"] = pd.to_numeric(issue_df["issue"].astype(str).str[:2], errors="coerce") + 2000
    return issue_df


def score_selector(selector: str, issue_matches: pd.DataFrame) -> pd.Series:
    if selector == "easy_prob":
        return issue_matches["fav_prob"]
    if selector == "easy_gap":
        return issue_matches["prob_gap"]
    if selector == "low_entropy":
        return -issue_matches["entropy"]
    if selector == "hard_fav_odds":
        return issue_matches["fav_odds"]
    if selector == "high_entropy":
        return issue_matches["entropy"]
    if selector == "draw_prob":
        return issue_matches["p_1"]
    if selector == "away_prob":
        return issue_matches["p_0"]
    if selector.startswith("middle_fav_"):
        target = float(selector.rsplit("_", 1)[1])
        return -(issue_matches["fav_odds"] - target).abs()
    raise ValueError(selector)


def prepare_issue_records(matches: pd.DataFrame) -> dict[int, dict]:
    records: dict[int, dict] = {}
    selectors = [
        "easy_prob",
        "easy_gap",
        "low_entropy",
        "hard_fav_odds",
        "high_entropy",
        "draw_prob",
        "away_prob",
        "middle_fav_1.55",
        "middle_fav_1.75",
        "middle_fav_1.95",
    ]
    for issue, group in matches.groupby("issue"):
        group = group.sort_values("match_no")
        rec = {
            "issue": int(issue),
            "match_no": group["match_no"].astype(int).tolist(),
            "result": group["result"].astype(str).tolist(),
            "fav_outcome": group["fav_outcome"].astype(str).tolist(),
            "second_outcome": group["second_outcome"].astype(str).tolist(),
            "long_outcome": group["long_outcome"].astype(str).tolist(),
            "fav_odds": group["fav_odds"].astype(float).tolist(),
            "entropy": group["entropy"].astype(float).tolist(),
            "fav_prob": group["fav_prob"].astype(float).tolist(),
            "prob_gap": group["prob_gap"].astype(float).tolist(),
            "p_1": group["p_1"].astype(float).tolist(),
            "p_0": group["p_0"].astype(float).tolist(),
            "orders": {},
        }
        for selector in selectors:
            if selector == "easy_prob":
                scores = rec["fav_prob"]
            elif selector == "easy_gap":
                scores = rec["prob_gap"]
            elif selector == "low_entropy":
                scores = [-item for item in rec["entropy"]]
            elif selector == "hard_fav_odds":
                scores = rec["fav_odds"]
            elif selector == "high_entropy":
                scores = rec["entropy"]
            elif selector == "draw_prob":
                scores = rec["p_1"]
            elif selector == "away_prob":
                scores = rec["p_0"]
            elif selector.startswith("middle_fav_"):
                target = float(selector.rsplit("_", 1)[1])
                scores = [-abs(item - target) for item in rec["fav_odds"]]
            else:
                raise ValueError(selector)
            rec["orders"][selector] = sorted(range(len(scores)), key=lambda idx: (-scores[idx], rec["match_no"][idx]))
        records[int(issue)] = rec
    return records


def outcome_sets(policy: str, param: str, selected: pd.DataFrame) -> list[tuple[str, ...]]:
    rows = list(selected.to_dict("records"))
    hard_order = sorted(range(len(rows)), key=lambda idx: (rows[idx]["fav_odds"], rows[idx]["entropy"]), reverse=True)
    easy_order = sorted(range(len(rows)), key=lambda idx: (rows[idx]["fav_prob"], rows[idx]["prob_gap"]), reverse=True)

    sets: list[tuple[str, ...]] = []
    if policy == "single_rank":
        rank = int(param)
        for row in rows:
            if rank == 1:
                sets.append((row["fav_outcome"],))
            elif rank == 2:
                sets.append((row["second_outcome"],))
            elif rank == 3:
                sets.append((row["long_outcome"],))
            else:
                raise ValueError(param)
        return sets

    if policy == "top2_all":
        return [tuple(dict.fromkeys((row["fav_outcome"], row["second_outcome"]))) for row in rows]

    if policy == "top3_all":
        return [OUTCOMES for _ in rows]

    if policy == "double_hard":
        double_count = int(param)
        double_idx = set(hard_order[:double_count])
        for idx, row in enumerate(rows):
            if idx in double_idx:
                sets.append(tuple(dict.fromkeys((row["fav_outcome"], row["second_outcome"]))))
            else:
                sets.append((row["fav_outcome"],))
        return sets

    if policy == "double_easy":
        double_count = int(param)
        double_idx = set(easy_order[:double_count])
        for idx, row in enumerate(rows):
            if idx in double_idx:
                sets.append(tuple(dict.fromkeys((row["fav_outcome"], row["second_outcome"]))))
            else:
                sets.append((row["fav_outcome"],))
        return sets

    if policy == "triple_hard_double_next":
        triple_count, double_count = [int(item) for item in param.split("_")]
        triple_idx = set(hard_order[:triple_count])
        double_idx = set(hard_order[triple_count : triple_count + double_count])
        for idx, row in enumerate(rows):
            if idx in triple_idx:
                sets.append(OUTCOMES)
            elif idx in double_idx:
                sets.append(tuple(dict.fromkeys((row["fav_outcome"], row["second_outcome"]))))
            else:
                sets.append((row["fav_outcome"],))
        return sets

    if policy == "threshold_double":
        fav_odds_threshold, gap_threshold = [float(item) for item in param.split("_")]
        for row in rows:
            if row["fav_odds"] >= fav_odds_threshold or row["prob_gap"] <= gap_threshold:
                sets.append(tuple(dict.fromkeys((row["fav_outcome"], row["second_outcome"]))))
            else:
                sets.append((row["fav_outcome"],))
        return sets

    if policy == "draw_cover":
        min_draw_prob = float(param)
        for row in rows:
            current = [row["fav_outcome"]]
            if row["p_1"] >= min_draw_prob and "1" not in current:
                current.append("1")
            sets.append(tuple(current))
        return sets

    raise ValueError(policy)


def outcome_sets_fast(policy: str, param: str, rec: dict, selected_idx: list[int]) -> list[tuple[str, ...]]:
    hard_order = sorted(selected_idx, key=lambda idx: (rec["fav_odds"][idx], rec["entropy"][idx]), reverse=True)
    easy_order = sorted(selected_idx, key=lambda idx: (rec["fav_prob"][idx], rec["prob_gap"][idx]), reverse=True)
    hard_position = {idx: pos for pos, idx in enumerate(hard_order)}
    easy_position = {idx: pos for pos, idx in enumerate(easy_order)}

    if policy == "single_rank":
        rank = int(param)
        if rank == 1:
            return [(rec["fav_outcome"][idx],) for idx in selected_idx]
        if rank == 2:
            return [(rec["second_outcome"][idx],) for idx in selected_idx]
        if rank == 3:
            return [(rec["long_outcome"][idx],) for idx in selected_idx]
        raise ValueError(param)

    if policy == "top2_all":
        return [tuple(dict.fromkeys((rec["fav_outcome"][idx], rec["second_outcome"][idx]))) for idx in selected_idx]

    if policy == "top3_all":
        return [OUTCOMES for _ in selected_idx]

    if policy == "double_hard":
        double_count = int(param)
        return [
            tuple(dict.fromkeys((rec["fav_outcome"][idx], rec["second_outcome"][idx])))
            if hard_position[idx] < double_count
            else (rec["fav_outcome"][idx],)
            for idx in selected_idx
        ]

    if policy == "double_easy":
        double_count = int(param)
        return [
            tuple(dict.fromkeys((rec["fav_outcome"][idx], rec["second_outcome"][idx])))
            if easy_position[idx] < double_count
            else (rec["fav_outcome"][idx],)
            for idx in selected_idx
        ]

    if policy == "triple_hard_double_next":
        triple_count, double_count = [int(item) for item in param.split("_")]
        choices = []
        for idx in selected_idx:
            pos = hard_position[idx]
            if pos < triple_count:
                choices.append(OUTCOMES)
            elif pos < triple_count + double_count:
                choices.append(tuple(dict.fromkeys((rec["fav_outcome"][idx], rec["second_outcome"][idx]))))
            else:
                choices.append((rec["fav_outcome"][idx],))
        return choices

    if policy == "threshold_double":
        fav_odds_threshold, gap_threshold = [float(item) for item in param.split("_")]
        choices = []
        for idx in selected_idx:
            if rec["fav_odds"][idx] >= fav_odds_threshold or rec["prob_gap"][idx] <= gap_threshold:
                choices.append(tuple(dict.fromkeys((rec["fav_outcome"][idx], rec["second_outcome"][idx]))))
            else:
                choices.append((rec["fav_outcome"][idx],))
        return choices

    if policy == "draw_cover":
        min_draw_prob = float(param)
        choices = []
        for idx in selected_idx:
            current = [rec["fav_outcome"][idx]]
            if rec["p_1"][idx] >= min_draw_prob and "1" not in current:
                current.append("1")
            choices.append(tuple(current))
        return choices

    raise ValueError(policy)


def subset_line_totals(outcome_choices: list[tuple[str, ...]], results: list[str]) -> tuple[int, int]:
    total_dp = [0] * 10
    win_dp = [0] * 10
    total_dp[0] = 1
    win_dp[0] = 1
    for choices, result in zip(outcome_choices, results):
        total_weight = len(choices)
        if result in OUTCOMES:
            win_weight = 1 if result in choices else 0
        else:
            win_weight = len(choices)
        for size in range(9, 0, -1):
            total_dp[size] += total_dp[size - 1] * total_weight
            win_dp[size] += win_dp[size - 1] * win_weight
    return total_dp[9], win_dp[9]


def build_strategies() -> list[Strategy]:
    selectors = [
        "easy_prob",
        "easy_gap",
        "low_entropy",
        "hard_fav_odds",
        "high_entropy",
        "draw_prob",
        "away_prob",
        "middle_fav_1.55",
        "middle_fav_1.75",
        "middle_fav_1.95",
    ]
    filters: list[tuple[str, Callable[[pd.DataFrame], pd.Series]]] = [
        ("all", lambda issue: pd.Series(True, index=issue.index)),
        ("avg_fav_odds_ge_1.65", lambda issue: issue["avg_fav_odds"] >= 1.65),
        ("avg_fav_odds_ge_1.75", lambda issue: issue["avg_fav_odds"] >= 1.75),
        ("avg_fav_odds_le_1.60", lambda issue: issue["avg_fav_odds"] <= 1.60),
        ("hard_count_ge_3", lambda issue: issue["hard_count"] >= 3),
        ("open_count_ge_6", lambda issue: issue["open_count"] >= 6),
        ("draw_top2_ge_8", lambda issue: issue["draw_top2_count"] >= 8),
        ("prev5_prize_ge_5000", lambda issue: issue["prev5_prize_avg"] >= 5000),
        ("prev5_prize_ge_12000", lambda issue: issue["prev5_prize_avg"] >= 12000),
        ("prev5_winners_le_10000", lambda issue: issue["prev5_winners_avg"] <= 10000),
    ]
    budgets = [None, 200, 1000, 5000, 20000]
    policies: list[tuple[str, str]] = []
    policies.extend(("single_rank", str(rank)) for rank in (1, 2, 3))
    policies.append(("top2_all", "all"))
    policies.extend(("double_hard", str(count)) for count in range(1, 8))
    policies.extend(("double_easy", str(count)) for count in range(1, 5))
    policies.extend(("triple_hard_double_next", f"{triple}_{double}") for triple in range(1, 4) for double in range(1, 5))
    policies.extend(("threshold_double", f"{fav}_{gap}") for fav in (1.6, 1.8, 2.0) for gap in (0.10, 0.16, 0.22))
    policies.extend(("draw_cover", str(prob)) for prob in (0.24, 0.28, 0.32))

    strategies: list[Strategy] = []
    for selector in selectors:
        for selected_count in range(9, 15):
            for policy, param in policies:
                for filter_name, filter_func in filters:
                    for budget in budgets:
                        name = f"{selector}|n{selected_count}|{policy}:{param}|{filter_name}|budget:{budget or 'none'}"
                        strategies.append(
                            Strategy(
                                name=name,
                                selector=selector,
                                selected_count=selected_count,
                                outcome_policy=policy,
                                outcome_param=param,
                                filter_name=filter_name,
                                filter_func=filter_func,
                                max_issue_stake=budget,
                            )
                        )
    return strategies


def precompute_base(strategy_key: tuple[str, int, str, str], issue_records: dict[int, dict]) -> pd.DataFrame:
    selector, selected_count, policy, param = strategy_key
    rows = []
    for issue, rec in issue_records.items():
        selected_idx = rec["orders"][selector][:selected_count]
        choices = outcome_sets_fast(policy, param, rec, selected_idx)
        results = [rec["result"][idx] for idx in selected_idx]
        total_lines, winning_lines = subset_line_totals(choices, results)
        rows.append(
            {
                "issue": issue,
                "selected_matches": ",".join(str(rec["match_no"][idx]) for idx in selected_idx),
                "choice_pattern": " ".join("".join(choice) for choice in choices),
                "total_lines": total_lines,
                "stake_yuan": total_lines * 2,
                "winning_lines": winning_lines,
            }
        )
    return pd.DataFrame(rows)


def evaluate_strategy(strategy: Strategy, base: pd.DataFrame, issue_features: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    df = base.merge(
        issue_features[
            [
                "issue",
                "draw_date",
                "historical_winners",
                "historical_prize",
                "base_pool_yuan",
                "avg_fav_odds",
                "hard_count",
                "open_count",
                "draw_top2_count",
                "prev5_prize_avg",
                "year",
            ]
        ],
        on="issue",
        how="left",
    )
    mask = strategy.filter_func(issue_features).reindex(issue_features.index).fillna(False)
    allowed_issues = set(issue_features.loc[mask, "issue"])
    df = df[df["issue"].isin(allowed_issues)].copy()
    if strategy.max_issue_stake is not None:
        df = df[df["stake_yuan"] <= strategy.max_issue_stake].copy()
    if df.empty:
        return {}, df

    df["raw_payout_yuan"] = df["winning_lines"] * df["historical_prize"]
    added_pool = df["stake_yuan"] * 0.64
    adjusted_prize = ((df["base_pool_yuan"] + added_pool) / (df["historical_winners"] + df["winning_lines"]).where(df["winning_lines"] > 0, 1)).fillna(0)
    df["adjusted_prize_per_line"] = adjusted_prize.where(df["winning_lines"] > 0, 0).clip(lower=0).map(math.floor)
    df["adjusted_payout_yuan"] = df["winning_lines"] * df["adjusted_prize_per_line"]
    df["raw_profit_yuan"] = df["raw_payout_yuan"] - df["stake_yuan"]
    df["adjusted_profit_yuan"] = df["adjusted_payout_yuan"] - df["stake_yuan"]
    df["hit"] = df["winning_lines"] > 0

    total_stake = df["stake_yuan"].sum()
    raw_payout = df["raw_payout_yuan"].sum()
    adjusted_payout = df["adjusted_payout_yuan"].sum()
    curve = df.sort_values("issue")["adjusted_profit_yuan"].cumsum()
    drawdown = (curve.cummax() - curve).max() if not curve.empty else 0
    last = df[df["year"] >= 2025]
    last_stake = last["stake_yuan"].sum()
    summary = {
        "strategy": strategy.name,
        "selector": strategy.selector,
        "selected_count": strategy.selected_count,
        "outcome_policy": strategy.outcome_policy,
        "outcome_param": strategy.outcome_param,
        "filter": strategy.filter_name,
        "max_issue_stake": strategy.max_issue_stake or "",
        "bet_issues": int(len(df)),
        "hit_issues": int(df["hit"].sum()),
        "hit_rate": float(df["hit"].mean()),
        "total_stake_yuan": float(total_stake),
        "raw_payout_yuan": float(raw_payout),
        "raw_profit_yuan": float(raw_payout - total_stake),
        "raw_roi": float(raw_payout / total_stake) if total_stake else 0.0,
        "adjusted_payout_yuan": float(adjusted_payout),
        "adjusted_profit_yuan": float(adjusted_payout - total_stake),
        "adjusted_roi": float(adjusted_payout / total_stake) if total_stake else 0.0,
        "avg_issue_stake_yuan": float(df["stake_yuan"].mean()),
        "max_issue_stake_yuan": float(df["stake_yuan"].max()),
        "max_drawdown_yuan": float(drawdown),
        "late_bet_issues": int(len(last)),
        "late_adjusted_roi": float(last["adjusted_payout_yuan"].sum() / last_stake) if last_stake else 0.0,
        "late_adjusted_profit_yuan": float(last["adjusted_payout_yuan"].sum() - last_stake) if last_stake else 0.0,
    }
    df.insert(0, "strategy", strategy.name)
    return summary, df


def prepare_base_metrics(base: pd.DataFrame, issue_features: pd.DataFrame) -> pd.DataFrame:
    df = base.merge(
        issue_features[
            [
                "issue",
                "draw_date",
                "historical_winners",
                "historical_prize",
                "base_pool_yuan",
                "avg_fav_odds",
                "hard_count",
                "open_count",
                "draw_top2_count",
                "prev5_prize_avg",
                "year",
            ]
        ],
        on="issue",
        how="left",
    )
    df["raw_payout_yuan"] = df["winning_lines"] * df["historical_prize"]
    added_pool = df["stake_yuan"] * 0.64
    denominator = (df["historical_winners"] + df["winning_lines"]).where(df["winning_lines"] > 0, 1)
    adjusted_prize = ((df["base_pool_yuan"] + added_pool) / denominator).fillna(0)
    df["adjusted_prize_per_line"] = adjusted_prize.where(df["winning_lines"] > 0, 0).clip(lower=0).map(math.floor)
    df["adjusted_payout_yuan"] = df["winning_lines"] * df["adjusted_prize_per_line"]
    df["raw_profit_yuan"] = df["raw_payout_yuan"] - df["stake_yuan"]
    df["adjusted_profit_yuan"] = df["adjusted_payout_yuan"] - df["stake_yuan"]
    df["hit"] = df["winning_lines"] > 0
    return df


def summarize_prepared(strategy: Strategy, prepared: pd.DataFrame, allowed_issues: set[int]) -> dict:
    issue = prepared["issue"].to_numpy()
    stake = prepared["stake_yuan"].to_numpy(dtype=float)
    raw_payout_values = prepared["raw_payout_yuan"].to_numpy(dtype=float)
    adjusted_payout_values = prepared["adjusted_payout_yuan"].to_numpy(dtype=float)
    adjusted_profit_values = prepared["adjusted_profit_yuan"].to_numpy(dtype=float)
    hit_values = prepared["hit"].to_numpy(dtype=bool)
    year_values = prepared["year"].to_numpy(dtype=float)

    mask = np.isin(issue, list(allowed_issues))
    if strategy.max_issue_stake is not None:
        mask &= stake <= strategy.max_issue_stake
    if not mask.any():
        return {}

    selected_stake = stake[mask]
    selected_raw_payout = raw_payout_values[mask]
    selected_adjusted_payout = adjusted_payout_values[mask]
    selected_profit = adjusted_profit_values[mask]
    selected_hit = hit_values[mask]
    selected_year = year_values[mask]

    total_stake = selected_stake.sum()
    raw_payout = selected_raw_payout.sum()
    adjusted_payout = selected_adjusted_payout.sum()
    curve = np.cumsum(selected_profit)
    drawdown = float((np.maximum.accumulate(curve) - curve).max()) if len(curve) else 0.0
    last_mask = selected_year >= 2025
    last_stake = selected_stake[last_mask].sum()
    last_adjusted_payout = selected_adjusted_payout[last_mask].sum()
    train_mask = selected_year < 2025
    train_stake = selected_stake[train_mask].sum()
    train_adjusted_payout = selected_adjusted_payout[train_mask].sum()
    return {
        "strategy": strategy.name,
        "selector": strategy.selector,
        "selected_count": strategy.selected_count,
        "outcome_policy": strategy.outcome_policy,
        "outcome_param": strategy.outcome_param,
        "filter": strategy.filter_name,
        "max_issue_stake": strategy.max_issue_stake or "",
        "bet_issues": int(mask.sum()),
        "hit_issues": int(selected_hit.sum()),
        "hit_rate": float(selected_hit.mean()),
        "total_stake_yuan": float(total_stake),
        "raw_payout_yuan": float(raw_payout),
        "raw_profit_yuan": float(raw_payout - total_stake),
        "raw_roi": float(raw_payout / total_stake) if total_stake else 0.0,
        "adjusted_payout_yuan": float(adjusted_payout),
        "adjusted_profit_yuan": float(adjusted_payout - total_stake),
        "adjusted_roi": float(adjusted_payout / total_stake) if total_stake else 0.0,
        "avg_issue_stake_yuan": float(selected_stake.mean()),
        "max_issue_stake_yuan": float(selected_stake.max()),
        "max_drawdown_yuan": float(drawdown),
        "late_bet_issues": int(last_mask.sum()),
        "late_adjusted_roi": float(last_adjusted_payout / last_stake) if last_stake else 0.0,
        "late_adjusted_profit_yuan": float(last_adjusted_payout - last_stake) if last_stake else 0.0,
        "train_bet_issues": int(train_mask.sum()),
        "train_adjusted_roi": float(train_adjusted_payout / train_stake) if train_stake else 0.0,
        "train_adjusted_profit_yuan": float(train_adjusted_payout - train_stake) if train_stake else 0.0,
    }


def detail_for_strategy(strategy: Strategy, prepared: pd.DataFrame, allowed_issues: set[int]) -> pd.DataFrame:
    mask = prepared["issue"].isin(allowed_issues)
    if strategy.max_issue_stake is not None:
        mask &= prepared["stake_yuan"] <= strategy.max_issue_stake
    df = prepared.loc[mask].copy()
    if not df.empty:
        df.insert(0, "strategy", strategy.name)
    return df


def write_report(
    output: Path,
    summary: pd.DataFrame,
    details: pd.DataFrame,
    combined: pd.DataFrame,
    issue_features: pd.DataFrame,
    min_issues: int,
) -> None:
    qualified = summary[
        (summary["bet_issues"] >= min_issues)
        & (summary["adjusted_profit_yuan"] > 0)
        & (summary["adjusted_roi"] > 1.0)
    ].copy()
    robust = qualified[
        (qualified["train_bet_issues"] >= min_issues)
        & (qualified["train_adjusted_roi"] > 1.0)
        & (qualified["late_bet_issues"] >= 15)
        & (qualified["late_adjusted_roi"] > 1.0)
    ].copy()
    core_cols = ["selector", "selected_count", "outcome_policy", "outcome_param", "filter"]
    top = qualified.sort_values(
        ["adjusted_roi", "adjusted_profit_yuan", "bet_issues"],
        ascending=[False, False, False],
    ).drop_duplicates(core_cols).head(20)
    robust_top = robust.sort_values(
        ["late_adjusted_roi", "train_adjusted_roi", "adjusted_roi", "adjusted_profit_yuan"],
        ascending=[False, False, False, False],
    ).drop_duplicates(core_cols).head(12)

    lines = []
    lines.append("# 体彩任九规则与高收益玩法回测探索")
    lines.append("")
    lines.append("## 回测口径")
    lines.append("")
    lines.append("- 数据：`data/renji_recent5_combined.csv`，共 "
                 f"{combined['issue'].nunique()} 期、{len(combined)} 场。")
    lines.append("- 玩法：从14场中选择9到14场；每个9场组合按所选胜平负展开，每注2元。")
    lines.append("- 命中：所展开的某注9场全部命中即中奖；`*`/`-` 等特殊赛果按任意已选结果均命中处理。")
    lines.append("- 收益：主指标使用“稀释后收益”，即把本策略新增投注和新增中奖注数纳入奖池近似重算，避免大复式虚高。")
    lines.append("- 筛选：策略至少下注 "
                 f"{min_issues} 期，且稀释后ROI>1、稀释后利润>0，才进入高收益候选。")
    lines.append("")
    lines.append("## 数据概览")
    lines.append("")
    prize = issue_features["historical_prize"]
    lines.append(
        f"- 任九单注奖金：中位数 {prize.median():.0f} 元，均值 {prize.mean():.0f} 元，最大 {prize.max():.0f} 元。"
    )
    lines.append(
        f"- 特殊/取消赛果场次：{int((~combined['result'].isin(OUTCOMES)).sum())} 场。"
    )
    lines.append(
        f"- 搜索策略数：{len(summary)}；符合高收益条件：{len(qualified)}；训练段与近两年验证段均为正收益的稳健候选：{len(robust)}。"
    )
    lines.append("")
    lines.append("## 推荐优先级")
    lines.append("")
    if robust_top.empty:
        lines.append("未找到满足近两年稳健性条件的策略；下面只列全样本正收益策略，实盘需极度谨慎。")
    else:
        for idx, row in enumerate(robust_top.itertuples(index=False), start=1):
            lines.append(
                f"{idx}. `{row.strategy}`：下注 {row.bet_issues} 期，"
                f"稀释ROI {row.adjusted_roi:.3f}，利润 {row.adjusted_profit_yuan:.0f} 元，"
                f"训练段ROI {row.train_adjusted_roi:.3f}，近两年ROI {row.late_adjusted_roi:.3f}，"
                f"平均单期成本 {row.avg_issue_stake_yuan:.0f} 元。"
            )
    lines.append("")
    lines.append("## 全样本ROI最高候选")
    lines.append("")
    if top.empty:
        lines.append("在当前搜索空间内，没有达到 ROI>1 且正利润的候选。")
    else:
        for idx, row in enumerate(top.itertuples(index=False), start=1):
            lines.append(
                f"{idx}. `{row.strategy}` | 期数 {row.bet_issues} | 命中率 {row.hit_rate:.3f} | "
                f"稀释ROI {row.adjusted_roi:.3f} | 稀释利润 {row.adjusted_profit_yuan:.0f} | "
                f"最大回撤 {row.max_drawdown_yuan:.0f}"
            )
    lines.append("")
    lines.append("## 玩法解释")
    lines.append("")
    lines.append("- `selector` 表示先选哪几场：`easy_*` 偏热门稳胆，`hard_*` 偏赔率开放场，`draw_prob` 偏平局权重，`middle_fav_x` 偏中等难度。")
    lines.append("- `n9` 到 `n14` 表示选入场次数；超过9场会自动展开所有任选9组合，成本随之上升。")
    lines.append("- `single_rank:1/2/3` 分别只买赔率第一低/第二低/第三低结果；`double_hard:k` 给最难的k场双选；`triple_hard_double_next:a_b` 给最难a场全包、接下来b场双选。")
    lines.append("- `filter` 是只在特定期次下注，例如赛程整体更开放、近5期奖金更高、平局进入前二概率较多等。")
    lines.append("")
    lines.append("## 风险与结论")
    lines.append("")
    lines.append("- 任九是浮动奖池彩票，历史正收益不代表未来可复制；策略越复杂，越可能过拟合。")
    lines.append("- 稀释奖金仍是近似：真实奖池还受奖池滚存、调节基金、投注截止后市场变化影响。")
    lines.append("- 当前脚本已经穷举了内置的选择器、覆盖方式、预算和期次过滤组合；没有进入上述列表的玩法，在本轮定义的搜索空间内未满足高收益条件。")
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Explore Renjiu backtest strategies.")
    parser.add_argument("--combined", type=Path, default=Path("data") / "renji_recent5_combined.csv")
    parser.add_argument("--issues", type=Path, default=Path("data") / "renji_issues.csv")
    parser.add_argument("--out-dir", type=Path, default=Path("data") / "strategy_exploration")
    parser.add_argument("--min-issues", type=int, default=30)
    parser.add_argument("--top-details", type=int, default=50)
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    combined = read_combined(args.combined)
    issues = read_issues(args.issues, combined)
    matches = add_match_features(combined)
    issue_features = add_issue_features(matches, issues)
    issue_records = prepare_issue_records(matches)

    strategies = build_strategies()
    summaries: list[dict] = []
    strategies_by_name = {strategy.name: strategy for strategy in strategies}
    strategies_by_key: dict[tuple[str, int, str, str], list[Strategy]] = defaultdict(list)
    for strategy in strategies:
        key = (strategy.selector, strategy.selected_count, strategy.outcome_policy, strategy.outcome_param)
        strategies_by_key[key].append(strategy)

    filter_funcs: dict[str, Callable[[pd.DataFrame], pd.Series]] = {}
    for strategy in strategies:
        filter_funcs.setdefault(strategy.filter_name, strategy.filter_func)
    filter_issue_sets = {
        name: set(issue_features.loc[func(issue_features).fillna(False), "issue"].astype(int))
        for name, func in filter_funcs.items()
    }
    cache: dict[tuple[str, int, str, str], pd.DataFrame] = {}
    evaluated = 0
    for key_index, (key, variants) in enumerate(strategies_by_key.items(), start=1):
        base = precompute_base(key, issue_records)
        prepared = prepare_base_metrics(base, issue_features)
        cache[key] = prepared
        for strategy in variants:
            summary = summarize_prepared(strategy, prepared, filter_issue_sets[strategy.filter_name])
            if summary:
                summaries.append(summary)
            evaluated += 1
        if key_index % 100 == 0:
            print(f"evaluated {evaluated}/{len(strategies)} strategies ({key_index}/{len(strategies_by_key)} base plays)")

    summary_df = pd.DataFrame(summaries)
    summary_df = summary_df.sort_values(
        ["adjusted_roi", "adjusted_profit_yuan", "bet_issues"],
        ascending=[False, False, False],
    )
    summary_path = args.out_dir / "renji_strategy_backtest_summary.csv"
    summary_df.to_csv(summary_path, index=False, encoding="utf-8-sig")

    qualified_names = set(
        summary_df[
            (summary_df["bet_issues"] >= args.min_issues)
            & (summary_df["adjusted_profit_yuan"] > 0)
            & (summary_df["adjusted_roi"] > 1.0)
        ]
        .head(args.top_details)["strategy"]
        .tolist()
    )
    if qualified_names:
        detail_frames = []
        for name in qualified_names:
            strategy = strategies_by_name[name]
            key = (strategy.selector, strategy.selected_count, strategy.outcome_policy, strategy.outcome_param)
            prepared = cache.get(key)
            if prepared is None:
                prepared = prepare_base_metrics(precompute_base(key, issue_records), issue_features)
            detail_frames.append(detail_for_strategy(strategy, prepared, filter_issue_sets[strategy.filter_name]))
        details_df = pd.concat(detail_frames, ignore_index=True)
    else:
        details_df = pd.DataFrame()
    details_path = args.out_dir / "renji_strategy_issue_details.csv"
    details_df.to_csv(details_path, index=False, encoding="utf-8-sig")

    issue_features.to_csv(args.out_dir / "renji_issue_features.csv", index=False, encoding="utf-8-sig")
    write_report(
        args.out_dir / "renji_strategy_recommendations.md",
        summary_df,
        details_df,
        combined,
        issue_features,
        args.min_issues,
    )
    print(f"wrote {summary_path}")
    print(f"wrote {details_path}")
    print(f"wrote {args.out_dir / 'renji_strategy_recommendations.md'}")
    print(f"strategies evaluated: {len(summary_df)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
