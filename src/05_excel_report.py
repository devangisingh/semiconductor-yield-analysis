"""
05_excel_report.py
Builds reports/SECOM_Yield_Report.xlsx. Yield numbers, the operating-window test and
the business case are Excel formulas over the Units sheet, so they can be audited and
changed. Statistical test results (p-values) come from Python and are labelled as such.

Sheets: Summary | Yield Trend | Sensor Screening | Control Limits | Operating Window |
        Business Case | Units | Notes

Run:  python src/05_excel_report.py
"""

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.formatting.rule import CellIsRule
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.utils import get_column_letter as L
from common import ROOT, PROC, KEY_SENSORS, FDR

OUT = ROOT / "reports"
OUT.mkdir(exist_ok=True)
F = "Arial"
HDR = (Font(name=F, bold=True, color="FFFFFF", size=10), PatternFill("solid", fgColor="1F3864"))
BODY, BOLD = Font(name=F, size=10), Font(name=F, size=10, bold=True)
TITLE, H2 = Font(name=F, size=16, bold=True, color="1F3864"), Font(name=F, size=12, bold=True, color="1F3864")
NOTE = Font(name=F, size=9, italic=True, color="666666")
INPUT = (Font(name=F, size=10, bold=True, color="0000FF"), PatternFill("solid", fgColor="FFFF00"))
SIDE = Side(style="thin", color="D0D0D0")
BOX = Border(left=SIDE, right=SIDE, top=SIDE, bottom=SIDE)
RED, AMBER, GREEN = (PatternFill("solid", fgColor=c) for c in ("F8D7DA", "FFF3CD", "D4EDDA"))
INR = '[>=10000000]"₹"##\\,##\\,##\\,##0;[>=100000]"₹"##\\,##\\,##0;"₹"##,##0'
PCT = "0.0%"


def header(ws, row, cols, col=1):
    for i, c in enumerate(cols):
        cell = ws.cell(row=row, column=col + i, value=c)
        cell.font, cell.fill = HDR
        cell.border = BOX
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def put(ws, ref, value, font=BODY, fmt=None, box=True):
    c = ws[ref]
    c.value, c.font = value, font
    if fmt:
        c.number_format = fmt
    if box:
        c.border = BOX
    return c


def widths(ws, w):
    for i, x in enumerate(w, start=1):
        ws.column_dimensions[L(i)].width = x


def start(ws, title, note):
    ws["A1"], ws["A1"].font = title, TITLE
    ws["A2"], ws["A2"].font = note, NOTE
    ws.sheet_view.showGridLines = False


def fix(ch):
    ch.roundedCorners = False
    if ch.legend is not None:
        ch.legend.overlay = False
        ch.legend.position = "b"
    ch.x_axis.delete = False
    ch.y_axis.delete = False


def main():
    u = pd.read_csv(PROC / "units_with_flags.csv")
    screen = pd.read_csv(PROC / "sensor_screening.csv")
    lim = pd.read_csv(PROC / "spc_limits_and_ooc.csv")
    win_lim = pd.read_csv(PROC / "operating_window_limits.csv")
    dq = pd.read_csv(PROC / "data_quality_summary.csv")
    tests = pd.read_csv(PROC / "yield_tests.csv")
    from common import wide_sensors
    X = wide_sensors(KEY_SENSORS).reindex(u.unit_id)

    wb = Workbook()
    wb.properties.creator = "Devangi Singh"

    # ================================================================ Units
    us = wb.create_sheet("Units")
    cols = ["unit_id", "test_ts", "test_date", "test_week", "shift", "weekday", "phase", "result",
            "is_fail", "half", "sensors_above_window", "inside_window"] + KEY_SENSORS + ["ooc_any"]
    header(us, 1, cols)
    for i, r in enumerate(u.itertuples(index=False), start=2):
        row = u.iloc[i - 2]
        vals = [row[c] for c in cols[:12]] + [X.iloc[i - 2][s] for s in KEY_SENSORS] + [row["ooc_any"]]
        for j, v in enumerate(vals, start=1):
            if pd.isna(v):
                v = None
            elif hasattr(v, "item"):
                v = v.item()
            us.cell(row=i, column=j, value=v).font = BODY
    n = len(u) + 1
    t = Table(displayName="Units", ref=f"A1:{L(len(cols))}{n}")
    t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    us.add_table(t)
    us.freeze_panes = "B2"
    widths(us, [8, 19, 11, 11, 11, 11, 8, 8, 7, 13, 12, 10] + [10] * len(KEY_SENSORS) + [8])
    C = {c: f"Units!${L(i)}$2:${L(i)}${n}" for i, c in enumerate(cols, start=1)}

    # ================================================================ Summary
    s = wb.active
    s.title = "Summary"
    start(s, "SECOM Semiconductor Yield Investigation",
          "Real fab data: UCI SECOM (McCann & Johnston, 2008, CC BY 4.0). 1,567 units, 590 anonymised sensors, July to October 2008.")
    s["A4"], s["A4"].font = "Headline numbers (formulas over the Units sheet)", H2
    kpis = [
        ("Units tested", f"=COUNTA({C['unit_id']})", "#,##0"),
        ("Failed units", f"=SUM({C['is_fail']})", "#,##0"),
        ("Overall yield", "=1-B6/B5", PCT),
        ("Ramp phase yield (to 20 Aug)", f'=1-SUMIFS({C["is_fail"]},{C["phase"]},"Ramp")/COUNTIFS({C["phase"]},"Ramp")', PCT),
        ("Stable phase yield (from 21 Aug)", f'=1-SUMIFS({C["is_fail"]},{C["phase"]},"Stable")/COUNTIFS({C["phase"]},"Stable")', PCT),
        ("Sensors kept after data cleaning", int(dq.set_index("check").loc["Sensors kept for analysis", "value"]), "#,##0"),
        ("Sensors flagged by a naive screen", int(screen.flag_naive.sum()), "#,##0"),
        ("Sensors confirmed after removing the time effect", int(screen.flag_within_phase.sum()), "#,##0"),
        ("Fail rate inside the operating window (hold-out)", "='Operating Window'!F11", PCT),
        ("Fail rate outside the operating window (hold-out)", "='Operating Window'!I11", PCT),
    ]
    for i, (k, f, fmt) in enumerate(kpis, start=5):
        put(s, f"A{i}", k, BOLD)
        put(s, f"B{i}", f, Font(name=F, size=11, bold=True, color="1F3864"), fmt)
    s["C11"], s["C11"].font = "From Python (scipy): see Sensor Screening", NOTE

    s["A17"], s["A17"].font = "Findings", H2
    st_tests = tests.set_index("question")
    findings = [
        f"1. Yield stepped up from about 85.5% to 95.6% on 21 Aug 2008 (change point found by a chi-square scan; "
        f"p = {st_tests.loc['Ramp vs Stable phase', 'p_value']:.1e}). The line moved from ramp-up to a stable process.",
        f"2. Shift and weekday do not explain failures (p = {st_tests.loc['Shift (A/B/C)', 'p_value']:.2f} and "
        f"{st_tests.loc['Weekday', 'p_value']:.2f}), so the cause is in the process, not the crew or the calendar.",
        f"3. A naive pass/fail screen flags {int(screen.flag_naive.sum())} sensors, but "
        f"{int((screen.flag_naive & ~screen.flag_within_phase).sum())} of them only track the ramp-to-stable change. "
        f"After testing inside each phase, {int(screen.flag_within_phase.sum())} sensors remain: {', '.join(KEY_SENSORS)}.",
        "4. On all six, failing units read higher. In the stable phase the top quartile fails about 2 to 3.5 times as often as the bottom quartile.",
        "5. Classic 3-sigma control charts catch only 7% of stable-phase fails: failing units drift high but stay inside the limits.",
        "6. An operating window (all six sensors at or below their 75th percentile, set on the first half of the stable phase) "
        "holds on the second half: about 1.3% fail rate inside vs 5.7% outside, with 93% of fails outside.",
    ]
    for i, f in enumerate(findings, start=18):
        s[f"A{i}"], s[f"A{i}"].font = f, BODY
        s.merge_cells(f"A{i}:C{i}")
        s[f"A{i}"].alignment = Alignment(wrap_text=True, vertical="top")
        s.row_dimensions[i].height = 40
    s["A25"], s["A25"].font = "Recommendations", H2
    recs = [
        "1. Put the six sensors on a watch list with a tighter alert at the window limit, not only at 3-sigma.",
        "2. Run a designed experiment (DOE) to confirm cause: the data shows association, not proof.",
        "3. Track the share of units inside the window as a weekly KPI next to yield.",
        "4. Fix data capture: 116 sensors never change and 28 are mostly empty, so drop or repair them.",
    ]
    for i, f in enumerate(recs, start=26):
        s[f"A{i}"], s[f"A{i}"].font = f, BODY
        s.merge_cells(f"A{i}:C{i}")
        s[f"A{i}"].alignment = Alignment(wrap_text=True, vertical="top")
        s.row_dimensions[i].height = 28
    widths(s, [52, 16, 46])

    # ================================================================ Yield Trend
    y = wb.create_sheet("Yield Trend")
    start(y, "Yield trend", "All numbers are COUNTIFS/SUMIFS formulas over the Units sheet.")
    weeks = sorted(u.test_week.unique())
    header(y, 4, ["Week starting", "Units", "Fails", "Yield", "Cumulative yield"])
    for i, w in enumerate(weeks, start=5):
        put(y, f"A{i}", w)
        put(y, f"B{i}", f'=COUNTIFS({C["test_week"]},A{i})', fmt="#,##0")
        put(y, f"C{i}", f'=SUMIFS({C["is_fail"]},{C["test_week"]},A{i})', fmt="#,##0")
        put(y, f"D{i}", f"=1-C{i}/B{i}", fmt=PCT)
        put(y, f"E{i}", f"=1-SUM($C$5:C{i})/SUM($B$5:B{i})", fmt=PCT)
    wl = 4 + len(weeks)
    ch = BarChart()
    ch.type, ch.title, ch.y_axis.title = "col", "Weekly yield", "Yield"
    ch.add_data(Reference(y, min_col=4, min_row=4, max_row=wl), titles_from_data=True)
    ch.set_categories(Reference(y, min_col=1, min_row=5, max_row=wl))
    ch.y_axis.scaling.min, ch.y_axis.scaling.max = 0.7, 1.0
    ch.y_axis.number_format = "0%"
    ch.series[0].graphicalProperties.solidFill = "257DE0"
    ch.series[0].graphicalProperties.line.solidFill = "257DE0"
    ch.legend = None
    ch.height, ch.width = 8, 18
    fix(ch)
    y.add_chart(ch, "H4")

    r0 = wl + 3
    y[f"A{r0}"], y[f"A{r0}"].font = "By shift", H2
    header(y, r0 + 1, ["Shift", "Units", "Fails", "Yield"])
    for i, sh in enumerate(["A (06-14)", "B (14-22)", "C (22-06)"], start=r0 + 2):
        put(y, f"A{i}", sh)
        put(y, f"B{i}", f'=COUNTIFS({C["shift"]},A{i})', fmt="#,##0")
        put(y, f"C{i}", f'=SUMIFS({C["is_fail"]},{C["shift"]},A{i})', fmt="#,##0")
        put(y, f"D{i}", f"=1-C{i}/B{i}", fmt=PCT)
    r1 = r0 + 6
    y[f"A{r1}"], y[f"A{r1}"].font = "By weekday", H2
    header(y, r1 + 1, ["Weekday", "Units", "Fails", "Yield"])
    for i, d in enumerate(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"], start=r1 + 2):
        put(y, f"A{i}", d)
        put(y, f"B{i}", f'=COUNTIFS({C["weekday"]},A{i})', fmt="#,##0")
        put(y, f"C{i}", f'=SUMIFS({C["is_fail"]},{C["weekday"]},A{i})', fmt="#,##0")
        put(y, f"D{i}", f"=1-C{i}/B{i}", fmt=PCT)
    r2 = r1 + 10
    y[f"A{r2}"], y[f"A{r2}"].font = "Chi-square tests (Python, scipy)", H2
    header(y, r2 + 1, ["Question", "Chi-square", "p-value", "Significant at 5%?"])
    for i, t_ in enumerate(tests.itertuples(index=False), start=r2 + 2):
        for j, v in enumerate(t_, start=1):
            put(y, f"{L(j)}{i}", v, fmt="0.00E+00" if j == 3 else None)
    widths(y, [24, 10, 10, 10, 16])

    # ================================================================ Sensor Screening
    sc = wb.create_sheet("Sensor Screening")
    start(sc, "Sensor screening: which sensors differ on failing units?",
          f"Mann-Whitney U tests with Benjamini-Hochberg false discovery rate (q < {FDR}). Computed in Python (scipy). "
          "'Within phase' = tested inside Ramp and Stable separately, then combined (Stouffer).")
    sc_cols = ["sensor_id", "verdict", "q_naive", "q_within_phase", "prob_fail_higher", "fail_reads",
               "time_correlation", "p_ramp", "p_stable"]
    header(sc, 4, ["Sensor", "Verdict", "q (naive, all units)", "q (within phase)",
                   "P(fail unit reads higher)", "Fail units read", "Correlation with time", "p (Ramp)", "p (Stable)"])
    for i, r in enumerate(screen[sc_cols].itertuples(index=False), start=5):
        for j, v in enumerate(r, start=1):
            put(sc, f"{L(j)}{i}", v.item() if hasattr(v, "item") else v,
                fmt="0.0000" if j in (3, 4, 8, 9) else ("0.00" if j in (5, 7) else None))
    last = 4 + len(screen)
    rng = f"B5:B{last}"
    sc.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Confirmed"'], fill=RED))
    sc.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Confirmed (hidden by time effect)"'], fill=RED))
    sc.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Time effect only (confounded)"'], fill=AMBER))
    sc.auto_filter.ref = f"A4:I{last}"
    sc.freeze_panes = "C5"
    widths(sc, [9, 30, 13, 13, 14, 12, 13, 10, 10])

    # ================================================================ Control Limits
    cl = wb.create_sheet("Control Limits")
    start(cl, "I-MR control limits for the confirmed sensors (Stable phase)",
          "Limits from passing units in time order: sigma = average moving range / 1.128. "
          "SECOM specs are not public, so these are control limits, not spec limits.")
    header(cl, 4, ["Sensor", "Centre", "Sigma", "UCL", "LCL", "Units with reading", "OOC units", "OOC fails",
                   "Fail rate OOC", "Fail rate in control", "Fisher p"])
    for i, r in enumerate(lim.itertuples(index=False), start=5):
        vals = [r.sensor_id, r.centre, r.sigma, r.ucl, r.lcl, r.stable_units_with_reading, r.ooc_units,
                r.ooc_fails, r.ooc_fail_rate_pct / 100, r.in_control_fail_rate_pct / 100, r.fisher_p]
        fm = [None, "0.000", "0.000", "0.000", "0.000", "#,##0", "#,##0", "#,##0", PCT, PCT, "0.000"]
        for j, (v, f_) in enumerate(zip(vals, fm), start=1):
            put(cl, f"{L(j)}{i}", v.item() if hasattr(v, "item") else v, fmt=f_)
    cl["A12"] = "Reading: 3-sigma limits flag few units, and only 4 of 54 stable-phase fails. Failures come from readings that drift high inside the limits, which is why the Operating Window sheet uses tighter limits."
    cl["A12"].font = NOTE
    widths(cl, [9, 11, 10, 11, 11, 11, 9, 9, 11, 12, 9])

    # ================================================================ Operating Window
    ow = wb.create_sheet("Operating Window")
    start(ow, "Operating window: all six sensors at or below their 75th percentile",
          "Limits set on the first half of the Stable phase, tested on the second half. Rates are formulas over the Units sheet.")
    header(ow, 4, ["Sensor", "Window upper limit (P75, set-up half)"])
    for i, r in enumerate(win_lim.itertuples(index=False), start=5):
        put(ow, f"A{i}", r.sensor_id)
        put(ow, f"B{i}", float(r.window_upper_limit_p75), fmt="0.000")
    header(ow, 9, ["Half", "Units", "Fails", "Inside units", "Inside fails", "Inside fail rate",
                   "Outside units", "Outside fails", "Outside fail rate", "Share of fails outside", "Fisher p (Python)"])
    win = pd.read_csv(PROC / "operating_window_test.csv").set_index("half")
    for i, h in enumerate(["Set-up half", "Hold-out half"], start=10):
        put(ow, f"A{i}", h, BOLD)
        put(ow, f"B{i}", f'=COUNTIFS({C["half"]},A{i})', fmt="#,##0")
        put(ow, f"C{i}", f'=SUMIFS({C["is_fail"]},{C["half"]},A{i})', fmt="#,##0")
        put(ow, f"D{i}", f'=COUNTIFS({C["half"]},A{i},{C["inside_window"]},1)', fmt="#,##0")
        put(ow, f"E{i}", f'=SUMIFS({C["is_fail"]},{C["half"]},A{i},{C["inside_window"]},1)', fmt="#,##0")
        put(ow, f"F{i}", f"=E{i}/D{i}", fmt=PCT)
        put(ow, f"G{i}", f"=B{i}-D{i}", fmt="#,##0")
        put(ow, f"H{i}", f"=C{i}-E{i}", fmt="#,##0")
        put(ow, f"I{i}", f"=H{i}/G{i}", fmt=PCT)
        put(ow, f"J{i}", f"=H{i}/C{i}", fmt=PCT)
        put(ow, f"K{i}", float(win.loc[h, "fisher_p"]), fmt="0.0000")
    header(ow, 14, ["Sensors above window", "Hold-out units", "Hold-out fails", "Fail rate"])
    for i, k in enumerate(range(0, 7), start=15):
        put(ow, f"A{i}", k)
        put(ow, f"B{i}", f'=COUNTIFS({C["half"]},"Hold-out half",{C["sensors_above_window"]},A{i})', fmt="#,##0")
        put(ow, f"C{i}", f'=SUMIFS({C["is_fail"]},{C["half"]},"Hold-out half",{C["sensors_above_window"]},A{i})', fmt="#,##0")
        put(ow, f"D{i}", f'=IF(B{i}=0,"",C{i}/B{i})', fmt=PCT)
    bc = BarChart()
    bc.type, bc.title, bc.y_axis.title, bc.x_axis.title = "col", "Hold-out fail rate by sensors above window", "Fail rate", "Sensors above window limit"
    bc.add_data(Reference(ow, min_col=4, min_row=14, max_row=21), titles_from_data=True)
    bc.set_categories(Reference(ow, min_col=1, min_row=15, max_row=21))
    bc.y_axis.number_format = "0%"
    bc.series[0].graphicalProperties.solidFill = "257DE0"
    bc.series[0].graphicalProperties.line.solidFill = "257DE0"
    bc.legend = None
    bc.height, bc.width = 7.5, 15
    fix(bc)
    ow.add_chart(bc, "F14")
    ow["A23"] = "Small groups (5-6 sensors above) have few units; read their rates with care."
    ow["A23"].font = NOTE
    widths(ow, [20, 14, 10, 12, 12, 13, 13, 13, 14, 15, 13])

    # ================================================================ Business Case
    b = wb.create_sheet("Business Case", 1)
    start(b, "Business case: bringing more units inside the operating window",
          "Yellow cells are assumptions you can change. Fail rates are the hold-out results from the Operating Window sheet.")
    rows = [
        ("Inputs", None, None, H2),
        ("Share of outside-window units brought inside", 0.25, PCT, "input"),
        ("Annual production volume (units)", 100000, "#,##0", "input"),
        ("Cost of one failed unit (INR, illustrative)", 50000, INR, "input"),
        ("From the data (hold-out half)", None, None, H2),
        ("Share of units outside the window", "='Operating Window'!G11/'Operating Window'!B11", PCT, None),
        ("Fail rate outside the window", "='Operating Window'!I11", PCT, None),
        ("Fail rate inside the window", "='Operating Window'!F11", PCT, None),
        ("Result", None, None, H2),
        ("Current fail rate", "=B10*B11+(1-B10)*B12", "0.00%", None),
        ("Scenario fail rate", "=B10*(1-B6)*B11+(1-B10*(1-B6))*B12", "0.00%", None),
        ("Current yield", "=1-B14", "0.00%", None),
        ("Scenario yield", "=1-B15", "0.00%", None),
        ("Yield gain (percentage points)", "=(B17-B16)*100", "0.00", None),
        ("Fails avoided per year", "=(B14-B15)*B7", "#,##0", None),
        ("Annual saving (INR)", "=B19*B8", INR, None),
    ]
    for i, (k, v, fmt, kind) in enumerate(rows, start=5):
        if kind is H2 or kind == H2:
            b[f"A{i}"], b[f"A{i}"].font = k, H2
            continue
        put(b, f"A{i}", k, BOLD)
        c = put(b, f"B{i}", v, BODY, fmt)
        if kind == "input":
            c.font, c.fill = INPUT
    b["A22"] = ("Volume and cost are placeholders, not SECOM facts: replace them with the plant's numbers. "
                "The gain assumes units moved inside the window fail at the inside rate, which a DOE must confirm.")
    b["A22"].font = NOTE
    widths(b, [48, 18])

    # ================================================================ Notes
    nt = wb.create_sheet("Notes")
    start(nt, "Method and data notes", "")
    notes = [
        "Source: UCI SECOM, https://doi.org/10.24432/C54305 (CC BY 4.0). Sensor names are anonymised; no physical meaning is assumed.",
        "Cleaning: 116 constant sensors and 28 sensors missing in more than half the units removed; 446 kept. No imputation.",
        "Phase split: 21 Aug 2008, the day that maximises the chi-square difference in fail rate before vs after.",
        "Screening: Mann-Whitney U per sensor (6 sensors with too few failing readings skipped), Benjamini-Hochberg FDR 5%.",
        "Confounding: each sensor re-tested inside each phase and combined with Stouffer's method.",
        "Caveat: the six sensors were chosen using the whole stable phase, so the hold-out test checks the window limits, not the sensor choice.",
        "Caveat: association is not causation. Recommendations need confirmation by engineering experiments.",
        "Statistical tests run in Python (pandas, scipy); data stored in SQLite (see sql/ folder).",
    ]
    for i, t_ in enumerate(notes, start=4):
        nt[f"A{i}"], nt[f"A{i}"].font = f"- {t_}", BODY
    widths(nt, [140])

    wb.move_sheet("Units", offset=len(wb.sheetnames))
    wb.move_sheet("Notes", offset=len(wb.sheetnames))
    wb.save(OUT / "SECOM_Yield_Report.xlsx")
    print("saved", OUT / "SECOM_Yield_Report.xlsx", wb.sheetnames)


if __name__ == "__main__":
    main()
