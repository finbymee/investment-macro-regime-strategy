#!/usr/bin/env python3
"""Reproduce the rolling macro regime strategy with an evidence threshold.

Install: python3 -m pip install openpyxl
Run: python3 rolling_regime_model_60m_min8.py /path/to/1115 --output rolling_output_60m_min8
The default windows are 60 months. Fewer than 8 same-regime months trigger
a 100% allocation to the risk-free asset for that investment month.

The output directory receives the monthly portfolio, all regime/ETF rankings,
and the summary metrics used in the workbook and report. Returns are decimals.
"""

import argparse
import calendar
from collections import Counter
import csv
from datetime import date
import json
from math import isfinite, sqrt
from pathlib import Path
from statistics import fmean, median, stdev

from openpyxl import load_workbook


TICKERS = ("SPY", "IEF", "GLD", "XLE", "XLK", "XLU")
SERIES = ("INDPRO", "CPIAUCSL")
REGIMES = {
    (True, False): "Expansion",
    (True, True): "Overheating",
    (False, False): "Slowdown",
    (False, True): "Stagflation",
}
WINDOW = 60
MIN_REGIME_MONTHS = 8


def month_index(value):
    if isinstance(value, date):
        return value.year * 12 + value.month - 1
    month = date.fromisoformat(value[:7] + "-01")
    return month.year * 12 + month.month - 1


def month_label(index):
    year, month = divmod(index, 12)
    return f"{year:04d}-{month + 1:02d}"


def checked_number(value, context):
    number = float(value)
    if not isfinite(number):
        raise ValueError(f"Nonfinite value in {context}")
    return number


def load_market(path):
    """Read only the months, adjusted-price returns, and the monthly RF proxy."""
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook["Monthly Panel"].iter_rows(min_row=3, max_col=11, values_only=True)
        header = next(rows)
        if (
            header[0] != "Month"
            or any(not str(header[i]).startswith(f"{ticker} return")
                   for i, ticker in enumerate(TICKERS, 1))
            or not str(header[10]).startswith("Monthly RF approx.")
        ):
            raise ValueError("Unexpected columns in Monthly Panel")

        market = {}
        for row in rows:
            if row[0] is None:
                continue
            index = month_index(row[0])
            if index in market:
                raise ValueError(f"Duplicate ETF month {month_label(index)}")
            values = dict(zip(TICKERS, row[1:7]))
            values["rf"] = row[10]
            if any(value is None for value in values.values()):
                raise ValueError(f"Missing ETF return or RF in {month_label(index)}")
            market[index] = {
                key: checked_number(value, f"{key} in {month_label(index)}")
                for key, value in values.items()
            }
        return market
    finally:
        workbook.close()


def load_pit(path):
    snapshots = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            series = row["series_id"]
            if series not in SERIES:
                continue
            asof = date.fromisoformat(row["asof"])
            available = date.fromisoformat(row["actual_available_date"])
            observation = date.fromisoformat(row["obs_date"])
            if (
                row["status"] != "ok"
                or available > asof
                or observation > asof
                or asof.day != calendar.monthrange(asof.year, asof.month)[1]
            ):
                raise ValueError(f"Invalid PIT row for {series} at {asof}")
            batch = snapshots.setdefault(month_index(asof), {})
            if series in batch:
                raise ValueError(f"Duplicate PIT row for {series} at {asof}")
            batch[series] = {
                "asof": asof.isoformat(),
                "observation": observation.isoformat(),
                "yoy": checked_number(row["yoy"], f"{series} at {asof}"),
            }
    return snapshots


def classify(signal, growth_cutoff, inflation_cutoff, *, equal_is_high):
    growth = signal["INDPRO"]["yoy"]
    inflation = signal["CPIAUCSL"]["yoy"]
    if equal_is_high:
        return REGIMES[growth >= growth_cutoff, inflation >= inflation_cutoff]
    return REGIMES[growth > growth_cutoff, inflation > inflation_cutoff]


def rank_regime(investment_month, regime, months, market, min_regime_months):
    sufficient = len(months) >= min_regime_months
    statistics = []
    for ticker in TICKERS:
        returns = [market[month][ticker] for month in months]
        excess = [market[month][ticker] - market[month]["rf"] for month in months]
        volatility = stdev(returns) if len(months) >= 2 else None
        excess_volatility = stdev(excess) if len(months) >= 2 else None
        mean_excess = fmean(excess) if excess else None
        statistics.append({
            "investment_month": month_label(investment_month),
            "regime": regime,
            "ticker": ticker,
            "historical_months": len(months),
            "mean_return_monthly": fmean(returns) if returns else None,
            "volatility_monthly": volatility,
            "mean_excess_return_monthly": mean_excess,
            "excess_volatility_monthly": excess_volatility,
            "sharpe_monthly": mean_excess / excess_volatility if excess_volatility else None,
            "rank": None,
            "sufficient_evidence": sufficient,
        })

    if not sufficient:
        return statistics

    # Rank the unrounded ratios. Break an exact tie by ticker.
    ranked = sorted(
        (row for row in statistics if row["sharpe_monthly"] is not None),
        key=lambda row: (-row["sharpe_monthly"], row["ticker"]),
    )
    for rank, row in enumerate(ranked, 1):
        row["rank"] = rank
    return sorted(statistics, key=lambda row: (row["rank"] or 99, row["ticker"]))


def run_model(market, snapshots, start, end, *, window=WINDOW,
              min_regime_months=MIN_REGIME_MONTHS, equal_is_high=True):
    if end < start:
        raise ValueError("The end month must be on or after the start month")
    if not 2 <= min_regime_months <= window:
        raise ValueError("Require 2 <= minimum same-regime months <= window")
    for month in range(start - window - 1, end):
        if set(snapshots.get(month, {})) != set(SERIES):
            raise ValueError(f"Missing PIT snapshot in {month_label(month)}")
    for month in range(start - window, end + 1):
        if month not in market:
            raise ValueError(f"Missing market return in {month_label(month)}")

    monthly, scores = [], []
    wealth = peak = 1.0
    for month in range(start, end + 1):
        history = range(month - window, month)
        growth_cutoff, inflation_cutoff = [
            median(snapshots[s][series]["yoy"] for s in history) for series in SERIES
        ]
        signal = snapshots[month - 1]
        current_regime = classify(signal, growth_cutoff, inflation_cutoff,
                                  equal_is_high=equal_is_high)
        # Each historical return month still uses its own pre-investment signal.
        groups = {regime: [] for regime in REGIMES.values()}
        for historical_month in history:
            regime = classify(snapshots[historical_month - 1], growth_cutoff, inflation_cutoff,
                              equal_is_high=equal_is_high)
            groups[regime].append(historical_month)
        selected = []
        for regime, months in groups.items():
            ranking = rank_regime(month, regime, months, market, min_regime_months)
            for score in ranking:
                score["selected"] = regime == current_regime and score["rank"] in (1, 2)
            scores.extend(ranking)
            if regime == current_regime:
                selected = [score for score in ranking if score["selected"]]
        matched_months = len(groups[current_regime])
        rf = market[month]["rf"]
        if matched_months < min_regime_months:
            decision = "Insufficient evidence"
            rf_weight = 1.0
            first = second = first_return = second_return = first_score = second_score = None
            portfolio_return = rf
        else:
            if len(selected) != 2:
                raise ValueError(f"Fewer than two usable Sharpe scores in {month_label(month)}")
            decision = "Invest in ETFs"
            rf_weight = 0.0
            first, second = (row["ticker"] for row in selected)
            first_return, second_return = market[month][first], market[month][second]
            first_score, second_score = (row["sharpe_monthly"] for row in selected)
            portfolio_return = (first_return + second_return) / 2
        wealth *= 1 + portfolio_return
        peak = max(peak, wealth)
        monthly.append({
            "investment_month": month_label(month),
            "signal_asof": signal["INDPRO"]["asof"],
            "growth_observation": signal["INDPRO"]["observation"],
            "inflation_observation": signal["CPIAUCSL"]["observation"],
            "growth_yoy": signal["INDPRO"]["yoy"],
            "inflation_yoy": signal["CPIAUCSL"]["yoy"],
            "growth_threshold": growth_cutoff,
            "inflation_threshold": inflation_cutoff,
            "regime": current_regime,
            "history_start": month_label(history.start),
            "history_end": month_label(history.stop - 1),
            "matched_months": matched_months,
            "decision": decision,
            "risk_free_weight": rf_weight,
            "rank_1_etf": first,
            "rank_2_etf": second,
            "rank_1_sharpe": first_score,
            "rank_2_sharpe": second_score,
            "rank_1_return": first_return,
            "rank_2_return": second_return,
            **{f"{ticker}_weight": 0.5 if ticker in (first, second) else 0.0
               for ticker in TICKERS},
            "rf": rf,
            "portfolio_return": portfolio_return,
            "wealth": wealth,
            "drawdown": wealth / peak - 1,
            "matched_return_months": " ".join(map(month_label, groups[current_regime])),
        })
    return monthly, scores


def summarize(monthly, *, window=WINDOW, min_regime_months=MIN_REGIME_MONTHS):
    returns = [row["portfolio_return"] for row in monthly]
    excess = [row["portfolio_return"] - row["rf"] for row in monthly]
    end_wealth = monthly[-1]["wealth"]
    worst = min(monthly, key=lambda row: row["drawdown"])
    observed_regimes = Counter(row["regime"] for row in monthly)
    holdings = Counter(row[key] for row in monthly for key in ("rank_1_etf", "rank_2_etf"))
    fallback_regimes = Counter(row["regime"] for row in monthly if row["risk_free_weight"] == 1.0)
    return {
        "start": monthly[0]["investment_month"],
        "end": monthly[-1]["investment_month"],
        "investment_months": len(monthly),
        "window_months": window,
        "minimum_regime_months": min_regime_months,
        "risk_free_months": sum(fallback_regimes.values()),
        "etf_months": len(monthly) - sum(fallback_regimes.values()),
        "annualized_return": end_wealth ** (12 / len(monthly)) - 1,
        "annualized_volatility": stdev(returns) * sqrt(12),
        "annualized_sharpe": fmean(excess) / stdev(excess) * sqrt(12),
        "maximum_drawdown": worst["drawdown"],
        "drawdown_trough_month": worst["investment_month"],
        "ending_wealth": end_wealth,
        "min_matched_months": min(row["matched_months"] for row in monthly),
        "median_matched_months": median(row["matched_months"] for row in monthly),
        "max_matched_months": max(row["matched_months"] for row in monthly),
        "regime_counts": {regime: observed_regimes[regime] for regime in REGIMES.values()},
        "risk_free_months_by_regime": {regime: fallback_regimes[regime] for regime in REGIMES.values()},
        "holding_months": {ticker: holdings[ticker] for ticker in TICKERS},
        "pair_change_months": sum(
            {previous["rank_1_etf"], previous["rank_2_etf"]}
            != {current["rank_1_etf"], current["rank_2_etf"]}
            for previous, current in zip(monthly, monthly[1:])
        ),
    }


def save_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.DictWriter(destination, fieldnames=tuple(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def parse_month(value):
    try:
        if len(value) == 7 and month_label(month_index(value)) == value:
            return month_index(value)
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Use YYYY-MM for the investment month")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source_folder", type=Path, help="Folder containing the original XLSX and PIT CSV")
    parser.add_argument("--output", type=Path, default=Path("rolling_output_60m_min8"))
    parser.add_argument("--start", type=parse_month, default=month_index("2013-01"))
    parser.add_argument("--end", type=parse_month, default=month_index("2025-12"))
    parser.add_argument("--window", type=int, default=WINDOW,
                        help="Months in both the macro and ETF estimation windows (default: 60)")
    parser.add_argument("--min-regime-months", type=int, default=MIN_REGIME_MONTHS,
                        help=f"Minimum same-regime months needed to invest in ETFs (default: {MIN_REGIME_MONTHS})")
    args = parser.parse_args()
    if not 2 <= args.min_regime_months <= args.window:
        parser.error("Require 2 <= --min-regime-months <= --window")

    market = load_market(args.source_folder / "Investments_数据集.xlsx")
    snapshots = load_pit(args.source_folder / "PIT_Monthly_Snapshots_2005_2025.csv")
    settings = {"window": args.window, "min_regime_months": args.min_regime_months}
    monthly, scores = run_model(market, snapshots, args.start, args.end, **settings)
    summary = summarize(monthly, **settings) if len(monthly) >= 2 else None
    args.output.mkdir(parents=True, exist_ok=True)
    save_csv(args.output / "monthly_portfolio.csv", monthly)
    save_csv(args.output / "regime_etf_rankings.csv", scores)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n",
                                            encoding="utf-8")
    print(f"Wrote {len(monthly)} investment months and {len(scores)} rankings to {args.output}")


if __name__ == "__main__":
    main()
