#!/usr/bin/env python3
"""Reproduce the Task 2–5 rolling models, benchmark tables and net wealth figure."""

import argparse
import calendar
from collections import Counter
from datetime import date
import json
from itertools import product
from fractions import Fraction
from math import ceil, sqrt
from pathlib import Path
from statistics import fmean, stdev

import numpy as np
from openpyxl import load_workbook

from rolling_regime_model_60m_min8 import (
    TICKERS, load_market, load_pit, month_index, month_label, run_model, save_csv,
)


FIRST, LAST = month_index("2013-01"), month_index("2025-12")
MONTHS = tuple(range(FIRST, LAST + 1))
MINIMUM_SHARE = Fraction(2, 15)
PRIMARY_WINDOW, ALTERNATE_WINDOW = 60, 90


def load_task1(path, columns):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = book["Sheet1"].iter_rows(values_only=True)
        header = next(rows)
        positions = [header.index(column) for column in columns]
        results = {}
        for row in rows:
            if row[0] in (None, "累计总收益"):
                continue
            if not isinstance(row[0], date):
                raise ValueError(f"Unexpected date in {path}: {row[0]}")
            key = month_index(row[0])
            if key in results:
                raise ValueError(f"Duplicate date in {path}: {row[0]}")
            results[key] = np.array([float(row[i]) for i in positions])
        if set(results) != set(MONTHS):
            raise ValueError(f"{path} does not cover exactly the 156 comparison months")
        return np.stack([results[month] for month in MONTHS])
    finally:
        book.close()


def wealth_and_drawdown(returns):
    wealth = np.cumprod(1 + np.asarray(returns))
    peak = np.maximum(1, np.maximum.accumulate(wealth))
    return wealth, wealth / peak - 1


def performance(returns, rf):
    wealth, dd = wealth_and_drawdown(returns)
    excess = np.asarray(returns) - rf
    trough = int(dd.argmin())
    return {
        "months": len(returns),
        "annualized_return": float(wealth[-1] ** (12 / len(returns)) - 1),
        "annualized_volatility": stdev(returns) * sqrt(12),
        "annualized_sharpe": fmean(excess) / stdev(excess) * sqrt(12),
        "maximum_drawdown": float(dd[trough]),
        "drawdown_trough": month_label(MONTHS[trough]),
        "ending_wealth": float(wealth[-1]),
    }


def allocations(rows):
    return np.array([[*(row[f"{ticker}_weight"] for ticker in TICKERS), row["risk_free_weight"]]
                     for row in rows])


def compare_windows(primary, alternate):
    weights_a, weights_b = allocations(primary), allocations(alternate)
    different_weights = np.any(weights_a != weights_b, axis=1)
    return {
        "different_regime": sum(a["regime"] != b["regime"] for a, b in zip(primary, alternate)),
        "different_allocation": int(different_weights.sum()),
        "different_rf_branch": int((weights_a[:, -1] != weights_b[:, -1]).sum()),
        "different_etf_pair_when_both_hold_etf": int(
            ((weights_a[:, -1] == 0) & (weights_b[:, -1] == 0) & different_weights).sum()
        ),
    }


def reconstructed_max_sharpe(market, window):
    """Prior-only max Sharpe with raw return covariance and weights in [0, 0.4].

    If the expected excess return is positive, let y = w / (mu @ w).
    On the transformed feasible set, minimizing y' Sigma y gives max Sharpe.
    With six assets, enumerate active lower/upper bounds and solve each
    equality-constrained minimum directly, keeping the best feasible candidate.
    """
    samples = np.array([
        [[*(market[s][t] for t in TICKERS), market[s]["rf"]]
         for s in range(month - window, month)]
        for month in MONTHS
    ])
    mu = (samples[:, :, :-1] - samples[:, :, -1:]).mean(axis=1)
    cov = np.stack([np.cov(history[:, :-1], rowvar=False, ddof=1) for history in samples])
    inverse = np.linalg.inv(cov)
    basis = np.eye(len(TICKERS))
    best = np.full(len(MONTHS), -np.inf)
    chosen = np.zeros_like(mu)
    for pattern in product((-1, 0, 1), repeat=len(TICKERS)):
        if pattern.count(1) > 2 or pattern.count(-1) > 3 or 0 not in pattern:
            continue
        restrictions = [basis[i] - 0.4 for i, x in enumerate(pattern) if x == 1]
        restrictions += [basis[i] for i, x in enumerate(pattern) if x == -1]
        c = np.empty((len(MONTHS), 1 + len(restrictions), len(TICKERS)))
        c[:, 0, :] = mu
        if restrictions:
            c[:, 1:, :] = restrictions
        rhs = np.zeros((len(MONTHS), c.shape[1], 1))
        rhs[:, 0, 0] = 1
        inverse_ct = inverse @ np.swapaxes(c, -1, -2)
        try:
            y = (inverse_ct @ np.linalg.solve(c @ inverse_ct, rhs)).squeeze(axis=-1)
        except np.linalg.LinAlgError:
            continue
        totals = y.sum(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            w = y / totals[:, None]
            sr = (w * mu).sum(axis=1) / np.sqrt(np.einsum("mi,mij,mj->m", w, cov, w))
        feasible = (totals > 0) & (w.min(axis=1) >= -1e-9) & (w.max(axis=1) <= 0.4 + 1e-9)
        improves = feasible & (sr > best)
        best[improves], chosen[improves] = sr[improves], w[improves]
    if not np.isfinite(best).all():
        raise ValueError("No positive-premium feasible reconstructed Markowitz allocation")
    return chosen


def build_figure(series, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from matplotlib.font_manager import FontProperties, findfont
    from matplotlib.ticker import StrMethodFormatter

    labels = ["Rolling 60m / min 8", "Six-ETF equal weight", "Markowitz"]
    chart_title = "Cumulative wealth from one dollar"
    font = None
    for family in ("Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC"):
        try:
            font = FontProperties(fname=findfont(family, fallback_to_default=False))
            labels = ["滚动 60 个月", "六只 ETF 等权", "Markowitz"]
            chart_title = "三种策略的累计净值"
            break
        except ValueError:
            continue
    dates = [date(2012, 12, 31)]
    for month in MONTHS:
        year, month0 = divmod(month, 12)
        dates.append(date(year, month0 + 1, calendar.monthrange(year, month0 + 1)[1]))
    fig, ax = plt.subplots(figsize=(7.2, 3.2), dpi=200)
    for key, label, color in zip(("rolling_60", "equal_weight", "markowitz"), labels,
                                 ("#0B7567", "#516B83", "#A85D3E")):
        ax.plot(dates, np.r_[1, wealth_and_drawdown(series[key])[0]], label=label,
                linewidth=1.8, color=color)
    ax.set_title(chart_title, loc="left", fontproperties=font, fontsize=11, color="#192F40", pad=10)
    ax.legend(loc="upper left", frameon=False, ncols=3, prop=font or {"size": 8})
    ax.xaxis.set_major_locator(mdates.YearLocator(2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.yaxis.set_major_formatter(StrMethodFormatter("${x:.0f}"))
    ax.set_ylim(0, 6.15)
    ax.set_xlim(dates[0], dates[-1])
    ax.grid(axis="y", color="#DCE3E8", linewidth=0.6)
    ax.tick_params(axis="both", colors="#465A6B", length=0, labelsize=8, pad=5)
    for name in ("top", "right", "left"):
        ax.spines[name].set_visible(False)
    ax.spines["bottom"].set_color("#B7C4CC")
    fig.tight_layout(pad=1.15)
    fig.savefig(output, dpi=200, facecolor="white", metadata={"Software": "Matplotlib"})
    plt.close(fig)


def main():
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=root / "data")
    parser.add_argument("--output", type=Path, default=root / "results")
    parser.add_argument("--no-figure", action="store_true", help="Skip the PNG chart")
    args = parser.parse_args()
    src, output = args.data, args.output
    market = load_market(src / "Investments_数据集.xlsx")
    snapshots = load_pit(src / "PIT_Monthly_Snapshots_2005_2025.csv")
    weights = load_task1(src / "Task1_Markowitz_Weights.xlsx", TICKERS)
    supplied = load_task1(src / "Task1_Portfolio_Returns.xlsx", ("Equal_Weight_Return", "Markowitz_Return"))
    realized = np.array([[market[month][ticker] for ticker in TICKERS] for month in MONTHS])
    rf = np.array([market[month]["rf"] for month in MONTHS])
    rebuilt = np.column_stack([realized.mean(axis=1), np.sum(weights * realized, axis=1)])
    if not np.allclose(supplied, rebuilt, rtol=0, atol=1e-12):
        raise ValueError("Task 1 returns differ from the original ETF returns and Task 1 weights")
    if not np.allclose(weights.sum(axis=1), 1, rtol=0, atol=1e-12):
        raise ValueError("Task 1 weights do not sum to one")

    roll = {}
    windows = {}
    for window in (PRIMARY_WINDOW, ALTERNATE_WINDOW):
        floor = ceil(window * MINIMUM_SHARE)
        monthly, ranking = run_model(market, snapshots, FIRST, LAST, window=window,
                                     min_regime_months=floor)
        assert len(monthly) == len(MONTHS) and len(ranking) == len(MONTHS) * 24
        assert all((row["matched_months"] < floor) == bool(row["risk_free_weight"]) for row in monthly)
        assert np.allclose(allocations(monthly).sum(axis=1), 1, rtol=0, atol=1e-14)
        destination = output / f"rolling_{window}"
        destination.mkdir(parents=True, exist_ok=True)
        save_csv(destination / "monthly_portfolio.csv", monthly)
        save_csv(destination / "regime_etf_rankings.csv", ranking)
        counts = Counter(row["regime"] for row in monthly)
        cash = Counter(row["regime"] for row in monthly if row["risk_free_weight"])
        windows[window] = {
            "minimum_regime_months": floor,
            "regime_counts": dict(counts),
            "risk_free_by_regime": {regime: cash[regime] for regime in counts},
            "risk_free_months": sum(cash.values()),
            "etf_months": len(monthly) - sum(cash.values()),
            "exact_floor_months": sum(row["matched_months"] == floor for row in monthly),
            "min_matched_months": min(row["matched_months"] for row in monthly),
        }
        roll[window] = monthly
    changes = compare_windows(roll[PRIMARY_WINDOW], roll[ALTERNATE_WINDOW])
    series = {
        "rolling_60": np.array([row["portfolio_return"] for row in roll[60]]),
        "equal_weight": supplied[:, 0],
        "markowitz": supplied[:, 1],
        "rolling_90": np.array([row["portfolio_return"] for row in roll[90]]),
    }
    perf = {key: performance(returns, rf) for key, returns in series.items()}
    save_csv(output / "task4_performance.csv", [
        {"strategy": key, **perf[key]} for key in ("rolling_60", "equal_weight", "markowitz")
    ])
    save_csv(output / "task5_sensitivity.csv", [
        {"window_months": window, "minimum_regime_months": windows[window]["minimum_regime_months"],
         "minimum_regime_share": float(MINIMUM_SHARE), **perf[f"rolling_{window}"],
         "risk_free_months": windows[window]["risk_free_months"], "etf_months": windows[window]["etf_months"],
         "min_matched_months": windows[window]["min_matched_months"],
         **{k: v if window == ALTERNATE_WINDOW else 0 for k, v in changes.items()}}
        for window in (PRIMARY_WINDOW, ALTERNATE_WINDOW)
    ])
    paths = {key: wealth_and_drawdown(values) for key, values in series.items()}
    save_csv(output / "monthly_comparison.csv", [
        {"investment_month": month_label(month), "rf": rf[i],
         **{f"{key}_return": returns[i] for key, returns in series.items()},
         **{f"{key}_wealth": value[0][i] for key, value in paths.items()},
         **{f"{key}_drawdown": value[1][i] for key, value in paths.items()}}
        for i, month in enumerate(MONTHS)
    ])

    independent_96 = reconstructed_max_sharpe(market, 96)
    independent_60 = reconstructed_max_sharpe(market, 60)
    audit = {
        "minimum_regime_share": str(MINIMUM_SHARE),
        "window_60": windows[60], "window_90": windows[90], "window_90_vs_60": changes,
        "equal_weight_reconstruction_max_abs_error": float(np.max(abs(supplied[:, 0] - rebuilt[:, 0]))),
        "markowitz_return_reconstruction_max_abs_error": float(np.max(abs(supplied[:, 1] - rebuilt[:, 1]))),
        "markowitz_weight_sum_max_abs_error": float(np.max(abs(weights.sum(axis=1) - 1))),
        "markowitz_observed_min_weight": float(weights.min()),
        "markowitz_observed_max_weight": float(weights.max()),
        "inferred_markowitz_96_max_weight_error": float(np.max(abs(weights - independent_96))),
        "inferred_markowitz_96_max_return_error": float(np.max(abs(supplied[:, 1] - np.sum(independent_96 * realized, axis=1)))),
        "reconstructed_markowitz_60_perf": performance(np.sum(independent_60 * realized, axis=1), rf),
    }
    (output / "audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
    if not args.no_figure:
        build_figure(series, output / "task4_cumulative_wealth.png")
    print(f"Reproduced both rolling models, Task 4 and Task 5 ({len(MONTHS)} months) in {output}")


if __name__ == "__main__":
    main()
