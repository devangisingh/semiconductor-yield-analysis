"""
04_spc_and_business_case.py
Turns the confirmed sensors into something a fab can act on.

1. Control limits (I-MR chart) for each confirmed sensor, from PASSING units of the
   Stable phase in time order:  centre = mean,  sigma = average moving range / 1.128,
   UCL/LCL = centre +/- 3 sigma.  The specs of SECOM are not public, so these are
   statistical control limits, not specification limits.
2. Out-of-control (OOC) check on every Stable-phase unit: is the fail rate of OOC units
   higher than that of in-control units? (Fisher exact test)
   Finding: few units cross 3-sigma limits, so classic SPC alone misses most fails.
3. Operating window: failing units read HIGHER on the confirmed sensors but mostly stay
   inside control limits. Window = every confirmed sensor at or below its 75th percentile.
   Cut-offs are set on the FIRST half of the Stable phase and checked on the SECOND half
   (a hold-out test, so the result is not fitted to the data it is judged on).
4. Business case: scenario model using the hold-out fail rates (also built in Excel).

Run:  python src/04_spc_and_business_case.py
"""

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats
from common import PROC, FIG, KEY_SENSORS, units, wide_sensors, BLUE, RED, MUTED, TEXT

sns.set_theme(style="whitegrid", rc={"axes.titleweight": "bold", "axes.edgecolor": "#d0d0d0"})


def imr_limits(series):
    centre = series.mean()
    sigma = series.diff().abs().mean() / 1.128
    return centre, sigma, centre + 3 * sigma, centre - 3 * sigma


def main():
    u = units().set_index("unit_id")
    u["test_ts"] = pd.to_datetime(u.test_ts)
    X = wide_sensors(KEY_SENSORS).reindex(u.index)
    stable = u.phase == "Stable"

    lim_rows, flags = [], pd.DataFrame(index=u.index)
    for s in KEY_SENSORS:
        base = X.loc[stable & (u.is_fail == 0), s].dropna()
        centre, sigma, ucl, lcl = imr_limits(base)
        flags[s] = (X[s] > ucl) | (X[s] < lcl)          # NaN reading -> not flagged
        st = stable & X[s].notna()
        ooc = st & flags[s]
        inc = st & ~flags[s]
        tab = [[u.is_fail[ooc].sum(), (u.is_fail[ooc] == 0).sum()],
               [u.is_fail[inc].sum(), (u.is_fail[inc] == 0).sum()]]
        p = stats.fisher_exact(tab)[1]
        lim_rows.append({
            "sensor_id": s, "centre": centre, "sigma": sigma, "ucl": ucl, "lcl": lcl,
            "stable_units_with_reading": int(st.sum()),
            "ooc_units": int(ooc.sum()), "ooc_fails": int(u.is_fail[ooc].sum()),
            "ooc_fail_rate_pct": 100 * u.is_fail[ooc].mean() if ooc.any() else np.nan,
            "in_control_fail_rate_pct": 100 * u.is_fail[inc].mean(),
            "fisher_p": p,
        })
    lim = pd.DataFrame(lim_rows)
    lim["fail_rate_ratio"] = lim.ooc_fail_rate_pct / lim.in_control_fail_rate_pct
    lim.to_csv(PROC / "spc_limits_and_ooc.csv", index=False, float_format="%.6g")
    print(lim.round(3).to_string(index=False))

    # ---- SPC summary on the Stable phase (any confirmed sensor out of control)
    any_ooc = flags[KEY_SENSORS].any(axis=1) & stable
    n_st, f_st = int(stable.sum()), int(u.is_fail[stable].sum())
    n_ooc, f_ooc = int(any_ooc.sum()), int(u.is_fail[any_ooc].sum())
    rate_in = u.is_fail[stable & ~any_ooc].mean()
    p_any = stats.fisher_exact([[f_ooc, n_ooc - f_ooc],
                                [f_st - f_ooc, (n_st - n_ooc) - (f_st - f_ooc)]])[1]
    spc = pd.Series({
        "Stable-phase units": n_st, "Stable-phase fails": f_st,
        "Units out of control on any confirmed sensor": n_ooc,
        "Fails among OOC units": f_ooc,
        "Share of all fails caught by 3-sigma SPC %": 100 * f_ooc / f_st,
        "Fail rate OOC %": 100 * f_ooc / n_ooc, "Fail rate in control %": 100 * rate_in,
        "Fisher exact p-value": p_any,
    }, name="value")
    spc.to_csv(PROC / "spc_summary.csv", header=True, index_label="metric", float_format="%.6g")
    print("\n" + spc.round(4).to_string())

    # ---- operating window with a time-based hold-out
    d = u[stable].copy()
    Xs = X[stable]
    split = d.test_ts.quantile(0.5)
    d["half"] = np.where(d.test_ts < split, "Set-up half", "Hold-out half")
    cut = Xs[d.half == "Set-up half"].quantile(0.75)
    d["sensors_above_window"] = (Xs > cut).sum(axis=1)       # missing reading counts as inside
    d["inside_window"] = (d.sensors_above_window == 0).astype(int)
    pd.DataFrame({"sensor_id": cut.index, "window_upper_limit_p75": cut.values}) \
      .to_csv(PROC / "operating_window_limits.csv", index=False, float_format="%.6g")

    win_rows = []
    for half in ["Set-up half", "Hold-out half"]:
        h = d[d.half == half]
        a_in, a_out = h[h.inside_window == 1], h[h.inside_window == 0]
        p = stats.fisher_exact([[a_out.is_fail.sum(), (a_out.is_fail == 0).sum()],
                                [a_in.is_fail.sum(), (a_in.is_fail == 0).sum()]])[1]
        win_rows.append({"half": half, "from": h.test_ts.min().date(), "to": h.test_ts.max().date(),
                         "units": len(h), "fails": int(h.is_fail.sum()),
                         "inside_units": len(a_in), "inside_fails": int(a_in.is_fail.sum()),
                         "inside_fail_rate_pct": 100 * a_in.is_fail.mean(),
                         "outside_units": len(a_out), "outside_fails": int(a_out.is_fail.sum()),
                         "outside_fail_rate_pct": 100 * a_out.is_fail.mean(),
                         "share_of_fails_outside_pct": 100 * a_out.is_fail.sum() / h.is_fail.sum(),
                         "fisher_p": p})
    win = pd.DataFrame(win_rows)
    win.to_csv(PROC / "operating_window_test.csv", index=False, float_format="%.6g")
    print("\n" + win.round(4).to_string(index=False))
    score = d.groupby(["half", "sensors_above_window"]).is_fail.agg(units="size", fails="sum").reset_index()
    score["fail_rate_pct"] = 100 * score.fails / score.units
    score.to_csv(PROC / "operating_window_by_score.csv", index=False, float_format="%.6g")

    # ---- business case scenario (hold-out rates, so nothing is fitted to itself)
    ho = win.set_index("half").loc["Hold-out half"]
    moved = 0.25                                  # scenario: a quarter of outside units brought inside
    out_share = ho.outside_units / ho.units
    rate_out, rate_inw = ho.outside_fail_rate_pct / 100, ho.inside_fail_rate_pct / 100
    base_fail = out_share * rate_out + (1 - out_share) * rate_inw
    new_fail = out_share * (1 - moved) * rate_out + (1 - out_share * (1 - moved)) * rate_inw
    case = pd.Series({
        "Hold-out units": ho.units,
        "Share of units outside the window %": 100 * out_share,
        "Fail rate outside the window %": 100 * rate_out,
        "Fail rate inside the window %": 100 * rate_inw,
        "Scenario: share of outside units brought inside %": 100 * moved,
        "Current yield (hold-out) %": 100 * (1 - base_fail),
        "Scenario yield %": 100 * (1 - new_fail),
        "Yield gain (percentage points)": 100 * (base_fail - new_fail),
        "Fails avoided per 10,000 units": 10000 * (base_fail - new_fail),
    }, name="value")
    case.to_csv(PROC / "business_case.csv", header=True, index_label="metric", float_format="%.6g")
    print("\n" + case.round(3).to_string())

    out = u.assign(**{f"ooc_{s}": flags[s].astype(int) for s in KEY_SENSORS},
                   ooc_any=flags[KEY_SENSORS].any(axis=1).astype(int))
    out = out.join(d[["half", "sensors_above_window", "inside_window"]])
    out.reset_index().to_csv(PROC / "units_with_flags.csv", index=False)

    # ---- control charts, Stable phase
    d = u[stable].copy()
    fig, axes = plt.subplots(3, 2, figsize=(14, 10), sharex=True)
    for ax, s in zip(axes.ravel(), KEY_SENSORS):
        L = lim.set_index("sensor_id").loc[s]
        v = X.loc[stable, s]
        ax.plot(d.test_ts, v, color=BLUE, lw=0.6, alpha=0.7)
        ok = (d.is_fail == 0) & v.notna()
        ax.scatter(d.test_ts[ok], v[ok], s=6, color=BLUE, alpha=0.6, label="Pass")
        bad = (d.is_fail == 1) & v.notna()
        ax.scatter(d.test_ts[bad], v[bad], s=40, color=RED, edgecolor="white", linewidth=0.6, zorder=5, label="Fail")
        for y, lab in [(L.ucl, "UCL"), (L.centre, "CL"), (L.lcl, "LCL")]:
            ax.axhline(y, ls="--" if lab != "CL" else "-", lw=1, color=MUTED)
            ax.text(d.test_ts.max(), y, f" {lab}", va="center", fontsize=8, color=MUTED)
        lo, hi = L.lcl - 2 * L.sigma, L.ucl + 4 * L.sigma
        clipped = int(((v > hi) | (v < lo)).sum())
        ax.set_ylim(lo, hi)
        ax.set_title(f"{s}: {int(L.ooc_units)} OOC units, fail rate {L.ooc_fail_rate_pct:.1f}% vs "
                     f"{L.in_control_fail_rate_pct:.1f}% in control" + (f" ({clipped} off-scale)" if clipped else ""),
                     fontsize=10)
        ax.tick_params(axis="x", rotation=30)
    axes[0, 0].legend(frameon=False, loc="upper left")
    fig.suptitle("I-charts for the confirmed sensors (Stable phase; limits from passing units)",
                 fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(); fig.savefig(FIG / "05_control_charts.png", dpi=150); plt.close(fig)

    # ---- operating window chart: fail rate by number of sensors above the window, per half
    sc = score.copy()
    sc["bucket"] = np.select([sc.sensors_above_window == 0, sc.sensors_above_window <= 2,
                              sc.sensors_above_window <= 4], ["0 (inside window)", "1-2", "3-4"], "5-6")
    sc = sc.groupby(["half", "bucket"])[["units", "fails"]].sum().reset_index()
    sc["fail_rate_pct"] = 100 * sc.fails / sc.units
    order = ["0 (inside window)", "1-2", "3-4", "5-6"]
    fig, ax = plt.subplots(figsize=(9, 4.5))
    w = 0.38
    for k, (half, col) in enumerate([("Set-up half", "#84b9f3"), ("Hold-out half", BLUE)]):
        g = sc[sc.half == half].set_index("bucket").reindex(order)
        xs = np.arange(4) + (k - 0.5) * w
        ax.bar(xs, g.fail_rate_pct, width=w, color=col, label=half)
        for x, r_, n_ in zip(xs, g.fail_rate_pct, g.units):
            ax.text(x, r_ + 0.3, f"{r_:.1f}%\nn={int(n_)}", ha="center", fontsize=8.5, color=TEXT)
    ax.set_xticks(range(4), order)
    ax.set_xlabel("Number of confirmed sensors reading above their window limit")
    ax.set_ylabel("Fail rate (%)")
    ax.set_ylim(0, sc.fail_rate_pct.max() * 1.3)
    ax.set_title("Operating window: units inside it rarely fail (holds on the hold-out half)")
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout(); fig.savefig(FIG / "06_operating_window.png", dpi=150); plt.close(fig)


if __name__ == "__main__":
    main()
