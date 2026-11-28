"""
02_yield_analysis.py
Yield over time, from SQL.

  1. runs every query in sql/analysis_queries.sql  -> data/processed/sql_<name>.csv
  2. change-point scan: which day splits the history into two periods with the most
     different fail rates? (chi-square for every candidate day) -> start of the Stable phase
     then tests whether yield really changed between the Ramp and Stable phases
  3. tests shift and weekday effects (chi-square)
  4. daily p-chart: limits from the Stable phase, flags days with too many fails

Run:  python src/02_yield_analysis.py
"""

import re
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
from common import ROOT, PROC, FIG, query, units, STABLE_FROM, BLUE, ORANGE, RED, GREY, TEXT, MUTED

sns.set_theme(style="whitegrid", rc={"axes.titleweight": "bold", "axes.edgecolor": "#d0d0d0"})


def run_sql_file():
    text = (ROOT / "sql" / "analysis_queries.sql").read_text()
    blocks = re.split(r"^-- name:\s*(\w+)\s*$", text, flags=re.M)[1:]
    results = {}
    for name, sql in zip(blocks[::2], blocks[1::2]):
        sql = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--")).strip()
        df = query(sql)
        df.to_csv(PROC / f"sql_{name}.csv", index=False)
        results[name] = df
    return results


def chi_square(u, col):
    tab = pd.crosstab(u[col], u["is_fail"])
    chi2, p, dof, _ = stats.chi2_contingency(tab)
    return round(chi2, 2), p


def main():
    res = run_sql_file()
    u = units()

    # ---- change-point scan (ignore the first and last 5 days: too few units on one side)
    days = sorted(u.test_date.unique())[5:-5]
    scan = pd.DataFrame([(d, *chi_square(u.assign(after=(u.test_date >= d).astype(int)), "after"))
                         for d in days], columns=["split_date", "chi_square", "p_value"])
    scan.to_csv(PROC / "change_point_scan.csv", index=False)
    best = scan.loc[scan.chi_square.idxmax(), "split_date"]
    print(f"Change point (max chi-square): {best}  | configured STABLE_FROM: {STABLE_FROM}")
    assert best == STABLE_FROM, "update STABLE_FROM in common.py and rerun 01_build_database.py"
    print(res["yield_by_phase"].to_string(index=False))

    tests = pd.DataFrame([
        ("Ramp vs Stable phase", *chi_square(u, "phase")),
        ("Shift (A/B/C)", *chi_square(u, "shift")),
        ("Weekday", *chi_square(u, "weekday")),
    ], columns=["question", "chi_square", "p_value"])
    tests["significant_at_5pct"] = np.where(tests.p_value < 0.05, "Yes", "No")
    tests.to_csv(PROC / "yield_tests.csv", index=False)
    print(tests.to_string(index=False))

    # ---- p-chart for daily fail rate, centre line and limits from the Stable phase
    d = res["yield_by_day"].copy()
    d["test_date"] = pd.to_datetime(d.test_date)
    stable = d[d.phase == "Stable"]
    p_bar = stable.fails.sum() / stable.units.sum()
    d["p_bar"] = p_bar
    d["ucl"] = p_bar + 3 * np.sqrt(p_bar * (1 - p_bar) / d.units)
    d["lcl"] = (p_bar - 3 * np.sqrt(p_bar * (1 - p_bar) / d.units)).clip(lower=0)
    MIN_DAY_UNITS = 5                       # a day with 1-4 units is too small to judge
    d["out_of_control"] = (d.fail_rate > d.ucl) & (d.units >= MIN_DAY_UNITS)
    d.to_csv(PROC / "p_chart_daily.csv", index=False)
    flagged = d[d.out_of_control]
    print(f"\np-chart centre line (Stable phase fail rate): {p_bar:.4f}")
    print("Days above UCL:\n", flagged[["test_date", "phase", "units", "fails", "fail_rate", "ucl"]].to_string(index=False))

    fig, ax = plt.subplots(figsize=(12, 4.5))
    ax.axvspan(d.test_date.min() - pd.Timedelta(days=1), pd.Timestamp(STABLE_FROM) - pd.Timedelta(hours=12), color=ORANGE, alpha=0.07)
    ax.text(d.test_date.min() + pd.Timedelta(days=2), 0.86, "Ramp phase", color=ORANGE, fontsize=10, fontweight="bold")
    ax.text(pd.Timestamp(STABLE_FROM) + pd.Timedelta(days=1), 0.86, "Stable phase", color=BLUE, fontsize=10, fontweight="bold")
    ax.step(d.test_date, d.ucl, where="mid", color=RED, lw=1, ls="--", label="UCL (3 sigma)")
    ax.axhline(p_bar, color=MUTED, lw=1, label=f"Centre line {p_bar:.1%}")
    ax.plot(d.test_date, d.fail_rate, color=BLUE, lw=1.5, marker="o", ms=4, label="Daily fail rate")
    ax.scatter(flagged.test_date, flagged.fail_rate, s=70, color=RED, zorder=5, label="Above UCL")
    small = d[d.units < MIN_DAY_UNITS]
    ax.scatter(small.test_date, small.fail_rate, s=40, facecolor="white", edgecolor=MUTED, zorder=6,
               label=f"Day with <{MIN_DAY_UNITS} units (not judged)")
    ax.set_ylim(0, 1.05)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_title("Daily fail rate p-chart (limits from the Stable phase)")
    ax.set_ylabel("Fail rate"); ax.set_xlabel("")
    ax.legend(frameon=False, ncol=5, loc="upper center", bbox_to_anchor=(0.5, -0.08), fontsize=9)
    fig.tight_layout(); fig.savefig(FIG / "02_p_chart_daily.png", dpi=150); plt.close(fig)

    # ---- weekly yield bars
    w = res["yield_by_week"].copy()
    fig, ax = plt.subplots(figsize=(12, 4.5))
    colors = [ORANGE if p == "Ramp" else (GREY if p == "Change week" else BLUE) for p in w.phase]
    ax.bar(w.test_week, w.yield_pct, color=colors, width=0.7)
    for i, r in w.iterrows():
        ax.text(i, r.yield_pct + 0.6, f"{r.yield_pct:.0f}%", ha="center", fontsize=9, color=TEXT)
        ax.text(i, 71, f"n={r.units}", ha="center", fontsize=8, color="white")
    ax.plot(w.test_week, w.cum_yield_pct, color=TEXT, lw=1.5, marker="o", ms=4, label="Cumulative yield")
    ax.set_ylim(70, 102)
    ax.set_title("Weekly yield: ramp phase (orange), change week (grey), stable phase (blue)")
    ax.set_ylabel("Yield %"); ax.set_xlabel("Week starting")
    ax.tick_params(axis="x", rotation=45)
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout(); fig.savefig(FIG / "01_weekly_yield.png", dpi=150); plt.close(fig)


if __name__ == "__main__":
    main()
