"""
03_sensor_screening.py
Which sensors behave differently on failing units? (statistics only, no ML)

Step 1, naive screen: for each of the 446 kept sensors, compare the readings of
        failing vs passing units with a Mann-Whitney U test (no normality assumption).
        446 tests at once will throw up false alarms, so p-values are corrected with the
        Benjamini-Hochberg false discovery rate (q-value).

Step 2, confounding check: yield changed sharply between the Ramp and Stable phases,
        and many sensors also drifted between the phases. A sensor that only tracks the
        calendar would look "linked to failures" without causing anything. So each sensor
        is tested again INSIDE each phase, and the two results are combined
        (Stouffer's method). Only sensors that still differ survive.

Output: data/processed/sensor_screening.csv, data/processed/key_sensor_quartiles.csv,
        figures/03_*.png

Run:  python src/03_sensor_screening.py
"""

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
from common import PROC, FIG, FDR, KEY_SENSORS, units, wide_sensors, query, BLUE, ORANGE, RED, GREY, TEXT, MUTED

sns.set_theme(style="whitegrid", rc={"axes.titleweight": "bold", "axes.edgecolor": "#d0d0d0"})
MIN_FAILS = 15     # need at least this many failing units with a reading to test a sensor


def mw_test(values, is_fail):
    f = values[is_fail == 1].dropna()
    p = values[is_fail == 0].dropna()
    if len(f) < MIN_FAILS or p.nunique() < 2:
        return np.nan, np.nan
    u = stats.mannwhitneyu(f, p, alternative="two-sided")
    # P(a failing unit reads higher than a passing unit): 0.5 = no difference
    return u.pvalue, u.statistic / (len(f) * len(p))


def main():
    u = units().set_index("unit_id")
    kept = query("SELECT sensor_id FROM dim_sensor WHERE kept = 1").sensor_id.tolist()
    X = wide_sensors().reindex(index=u.index, columns=kept)
    days = (pd.to_datetime(u.test_ts) - pd.to_datetime(u.test_ts).min()).dt.days

    rows = []
    for s in kept:
        p_all, a_all = mw_test(X[s], u.is_fail)
        p_r, a_r = mw_test(X.loc[u.phase == "Ramp", s], u.is_fail[u.phase == "Ramp"])
        p_s, a_s = mw_test(X.loc[u.phase == "Stable", s], u.is_fail[u.phase == "Stable"])
        rows.append({"sensor_id": s, "p_naive": p_all, "prob_fail_higher": a_all,
                     "p_ramp": p_r, "prob_fail_higher_ramp": a_r,
                     "p_stable": p_s, "prob_fail_higher_stable": a_s,
                     "time_correlation": X[s].corr(days, method="spearman")})
    r = pd.DataFrame(rows).dropna(subset=["p_naive", "p_ramp", "p_stable"]).reset_index(drop=True)

    # Benjamini-Hochberg q-values
    r["q_naive"] = stats.false_discovery_control(r.p_naive)
    # Stouffer: signed z from each phase, combined with equal weight
    z = lambda p, a: stats.norm.isf(p / 2) * np.sign(a - 0.5)
    r["z_within_phase"] = (z(r.p_ramp, r.prob_fail_higher_ramp) + z(r.p_stable, r.prob_fail_higher_stable)) / np.sqrt(2)
    r["p_within_phase"] = 2 * stats.norm.sf(r.z_within_phase.abs())
    r["q_within_phase"] = stats.false_discovery_control(r.p_within_phase)

    r["flag_naive"] = r.q_naive < FDR
    r["flag_within_phase"] = r.q_within_phase < FDR
    r["verdict"] = np.select(
        [r.flag_naive & r.flag_within_phase, r.flag_naive & ~r.flag_within_phase, ~r.flag_naive & r.flag_within_phase],
        ["Confirmed", "Time effect only (confounded)", "Confirmed (hidden by time effect)"], "Not linked")
    r["fail_reads"] = np.where(r.prob_fail_higher > 0.5, "Higher", "Lower")
    r = r.sort_values("p_within_phase")
    r.to_csv(PROC / "sensor_screening.csv", index=False, float_format="%.6g")

    confirmed = r[r.flag_within_phase].sensor_id.tolist()
    print(f"Sensors tested: {len(r)}")
    print(f"Flagged by naive screen (q<{FDR}): {int(r.flag_naive.sum())}")
    print(f"Still flagged after controlling for phase: {len(confirmed)} -> {confirmed}")
    print(r.head(10)[["sensor_id", "q_naive", "q_within_phase", "prob_fail_higher", "time_correlation", "verdict"]].to_string(index=False))
    assert sorted(confirmed) == sorted(KEY_SENSORS), "update KEY_SENSORS in common.py"

    # ---- chart 1: naive vs within-phase evidence
    fig, ax = plt.subplots(figsize=(8.5, 6))
    lx, ly = -np.log10(r.q_naive.clip(lower=1e-12)), -np.log10(r.q_within_phase.clip(lower=1e-12))
    colours = np.select([r.flag_within_phase, r.flag_naive], [RED, ORANGE], GREY)
    ax.scatter(lx, ly, c=colours, s=28, alpha=0.85, edgecolor="white", linewidth=0.5)
    thr = -np.log10(FDR)
    ax.axvline(thr, ls="--", lw=1, color=MUTED); ax.axhline(thr, ls="--", lw=1, color=MUTED)
    # label confirmed sensors; points that sit on top of each other share one label
    pts = r[r.flag_within_phase].assign(x=lambda d: -np.log10(d.q_naive), y=lambda d: -np.log10(d.q_within_phase))
    pts = pts.sort_values(["y", "x"])
    clusters, cur = [], []
    for _, p in pts.iterrows():
        if cur and (abs(p.y - cur[0].y) > 0.05 or p.x - cur[-1].x > 0.4):
            clusters.append(cur); cur = []
        cur.append(p)
    clusters.append(cur)
    for c in clusters:
        ax.annotate(", ".join(sorted(p.sensor_id for p in c)),
                    (np.mean([p.x for p in c]), np.mean([p.y for p in c])), xytext=(0, 9),
                    textcoords="offset points", ha="center", fontsize=9.5, fontweight="bold", color=TEXT)
    n_naive, n_conf = int(r.flag_naive.sum()), len(confirmed)
    ax.text(0.98, 0.04, f"{n_naive} sensors flagged by the naive screen\n"
                        f"{n_naive - int((r.flag_naive & r.flag_within_phase).sum())} of them only track the time effect\n"
                        f"{n_conf} confirmed after controlling for phase",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=10, color=TEXT,
            bbox=dict(facecolor="white", edgecolor="#d0d0d0"))
    ax.set_xlabel("Naive screen evidence  (-log10 q, all units)")
    ax.set_ylabel("Within-phase evidence  (-log10 q)")
    ax.set_title("Sensor screening: most 'failure sensors' are a time effect")
    from matplotlib.lines import Line2D
    ax.legend(handles=[Line2D([], [], marker="o", ls="", color=c, label=l) for c, l in
                       [(RED, "Confirmed"), (ORANGE, "Time effect only"), (GREY, "Not linked")]],
              frameon=True, loc="center right")
    ax.set_ylim(top=ly.max() + 0.25)
    fig.tight_layout(); fig.savefig(FIG / "03_sensor_screening.png", dpi=150); plt.close(fig)

    # ---- chart 2: fail rate by reading quartile, Stable phase (what an engineer acts on)
    st = u.phase == "Stable"
    qrows = []
    for s in sorted(confirmed):
        q = pd.qcut(X.loc[st, s], 4, labels=["Q1 (lowest)", "Q2", "Q3", "Q4 (highest)"])
        g = u.loc[st].groupby(q, observed=True).is_fail.agg(units="size", fails="sum").reset_index()
        g.columns = ["quartile", "units", "fails"]
        g["fail_rate_pct"] = (g.fails / g.units * 100).round(2)
        g["range"] = X.loc[st, s].groupby(q, observed=True).agg(lambda v: f"{v.min():.3g} to {v.max():.3g}").values
        g.insert(0, "sensor_id", s)
        qrows.append(g)
    qt = pd.concat(qrows)
    qt.to_csv(PROC / "key_sensor_quartiles.csv", index=False)

    fig, axes = plt.subplots(2, 3, figsize=(13, 7), sharey=True)
    axes = axes.ravel()
    base = u.loc[st, "is_fail"].mean() * 100
    for ax, s in zip(axes, sorted(confirmed)):
        g = qt[qt.sensor_id == s]
        ax.bar(range(4), g.fail_rate_pct, color=BLUE, width=0.65)
        ax.axhline(base, ls="--", lw=1, color=MUTED)
        for i, v in enumerate(g.fail_rate_pct):
            ax.text(i, v + 0.15, f"{v:.1f}%", ha="center", fontsize=9)
        ax.set_xticks(range(4), ["Q1\nlow", "Q2", "Q3", "Q4\nhigh"])
        ax.set_title(s)
    for ax in axes[::3]:
        ax.set_ylabel("Fail rate % (Stable phase)")
    fig.suptitle(f"Fail rate by sensor reading quartile, Stable phase (dashed line = phase average {base:.1f}%)",
                 fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(); fig.savefig(FIG / "04_fail_rate_by_quartile.png", dpi=150); plt.close(fig)
    print(qt.to_string(index=False))


if __name__ == "__main__":
    main()
