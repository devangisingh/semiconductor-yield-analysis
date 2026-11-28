# Power BI dashboard: build guide (SECOM yield)

Build the dashboard in Power BI Desktop (free, Windows). The first time takes about 2 hours.

## 1. Load the data

Home > Get data > Text/CSV, from `data/processed/`:

| Table | File | Grain |
|---|---|---|
| `units` | `units_with_flags.csv` | one row per production unit |
| `sensors` | `sensor_profile.csv` | one row per sensor (data quality) |
| `screening` | `sensor_screening.csv` | one row per tested sensor |
| `spc` | `spc_limits_and_ooc.csv` | one row per confirmed sensor |
| `window_score` | `operating_window_by_score.csv` | half × sensors above window |
| `p_chart` | `p_chart_daily.csv` | one row per day |

Alternatively, connect to `data/processed/secom.db` through an SQLite ODBC driver and use the SQL in `sql/analysis_queries.sql`. That route is more realistic for a fab data warehouse.

In Power Query:
- `test_ts` = Date/Time; `test_date` and `test_week` = Date.
- `is_fail`, `inside_window`, `ooc_any` and `sensors_above_window` = Whole number.

## 2. Model

- Add a Date table (Modeling > New table): `Date = CALENDAR(DATE(2008,7,14), DATE(2008,10,19))`
- Relate `Date[Date]` to `units[test_date]` and to `p_chart[test_date]`.
- `screening[sensor_id]` → `spc[sensor_id]` (one-to-one, single direction).

## 3. DAX measures

```DAX
Units = COUNTROWS ( units )
Fails = SUM ( units[is_fail] )
Yield % = 1 - DIVIDE ( [Fails], [Units] )
Fail Rate % = DIVIDE ( [Fails], [Units] )

Yield % Ramp   = CALCULATE ( [Yield %], units[phase] = "Ramp" )
Yield % Stable = CALCULATE ( [Yield %], units[phase] = "Stable" )
Yield Step (pts) = ( [Yield % Stable] - [Yield % Ramp] ) * 100

Cumulative Yield % =
    VAR d = MAX ( 'Date'[Date] )
    RETURN CALCULATE ( [Yield %], 'Date'[Date] <= d, ALL ( 'Date' ) )

Inside Window Units = CALCULATE ( [Units], units[inside_window] = 1 )
Inside Window Fail % = CALCULATE ( [Fail Rate %], units[inside_window] = 1 )
Outside Window Fail % = CALCULATE ( [Fail Rate %], units[inside_window] = 0, NOT ISBLANK ( units[half] ) )
Share Inside Window % = DIVIDE ( [Inside Window Units], CALCULATE ( [Units], NOT ISBLANK ( units[half] ) ) )

Confirmed Sensors = CALCULATE ( COUNTROWS ( screening ), screening[flag_within_phase] = TRUE () )
Naive Flags       = CALCULATE ( COUNTROWS ( screening ), screening[flag_naive] = TRUE () )
False Leads       = [Naive Flags] - CALCULATE ( COUNTROWS ( screening ), screening[flag_naive] = TRUE (), screening[flag_within_phase] = TRUE () )

-- what-if parameter: Modeling > New parameter > "Share Moved" 0 to 1, step 0.05, default 0.25
Scenario Fail % =
    VAR outShare = 1 - [Share Inside Window %]
    RETURN outShare * ( 1 - [Share Moved Value] ) * [Outside Window Fail %]
         + ( 1 - outShare * ( 1 - [Share Moved Value] ) ) * [Inside Window Fail %]
Scenario Yield Gain (pts) =
    ( ( 1 - [Scenario Fail %] ) - ( 1 - CALCULATE ( [Fail Rate %], NOT ISBLANK ( units[half] ) ) ) ) * 100
```

## 4. Pages

**1. Yield overview**
- Cards: Units, Yield %, Yield % Ramp, Yield % Stable, Yield Step (pts)
- Column chart: X = test_week, Y = Yield %, Legend = phase; line: Cumulative Yield %
- Line chart from `p_chart`: fail_rate, ucl and p_bar by test_date (the p-chart)
- Bar charts: Fail Rate % by shift and by weekday, each with a note that p > 0.05 (no effect)
- Slicer: phase

**2. Sensor screening**
- Cards: Naive Flags (20), False Leads (17), Confirmed Sensors (6)
- Scatter: X = -log10(q_naive), Y = -log10(q_within_phase), Legend = verdict. Add these as calculated columns: `naive_evidence = -LOG10(MAX(screening[q_naive], 1E-12))`
- Table: sensor_id, verdict, q values, prob_fail_higher, time_correlation, filtered to verdicts other than "Not linked"
- Data-quality donut from `sensors`: kept vs constant vs mostly missing

**3. Control and operating window**
- Table from `spc`: limits, OOC units, fail rates
- Column chart from `window_score`: X = sensors_above_window, Y = fail_rate_pct, Legend = half
- Cards: Inside Window Fail %, Outside Window Fail %, Share Inside Window %
- What-if slicer (Share Moved) with cards for Scenario Fail % and Scenario Yield Gain (pts)

## 5. Finish

- Colours: Ramp in orange, Stable in blue, confirmed sensors in red, false leads in amber.
- Export to PDF as `reports/SECOM_Yield_Dashboard.pdf` and add screenshots to the README.
