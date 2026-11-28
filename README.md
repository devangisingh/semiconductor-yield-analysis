# Semiconductor Yield Analysis (SECOM)

Why do units fail at line test, and what should the fab actually watch?

Most SECOM notebooks on GitHub go straight to a classifier. I wanted to treat it the way a yield or quality engineer would: get the data into proper tables, look at yield over time, find out which sensors are really linked to failures, check whether control charts would have caught them, and put a number on the fix. No machine learning, just SQL, pandas and standard statistics.

**Data:** [SECOM, UCI Machine Learning Repository](https://doi.org/10.24432/C54305) (McCann & Johnston, 2008, CC BY 4.0). It covers 1,567 units from a real semiconductor line, 590 anonymised sensor readings per unit, and a pass/fail line test result, July to October 2008.

📊 **Pitch deck:** [reports/SECOM_Yield_Pitch_Deck.pdf](reports/SECOM_Yield_Pitch_Deck.pdf)  
📄 **One-page summary:** [reports/Executive_Summary.md](reports/Executive_Summary.md)

![Sensor screening](figures/03_sensor_screening.png)

## What I found

**1. Yield stepped up on 21 Aug 2008, from 85.5% to 95.6%.** I didn't pick that date by eye. I tested every possible split date and kept the one with the biggest difference in fail rate (chi-square, p ≈ 7e-11). Shift and weekday make no difference (p = 0.88 and 0.24), so whatever changed was in the process.

**2. Most of the "failure sensors" are false leads.** A straight pass-vs-fail comparison flags 20 sensors. But many sensors also shifted when the line moved from ramp-up to stable, and fail rates were much higher during ramp-up, so a sensor can look guilty just because it tracks the calendar. Re-testing inside each period leaves 6 sensors: S021, S200, S205, S333, S336 and S477. On all six, failing units read higher.

**3. Standard 3-sigma control charts would have missed most of it.** Only 4 of the 54 stable-period failures crossed a control limit. The failing units drift high but stay inside the limits.

**4. A tighter operating window works.** If all six sensors sit at or below their 75th percentile, units failed 1.3% of the time, against 5.7% for the rest. I set those limits on the first half of the stable period and checked them on the second half, so the result isn't just fitting the data it's judged on. 93% of failures fall outside the window.

**5. What it's worth:** bringing a quarter of the out-of-window units back inside adds about 0.8 yield points, or roughly 82 fewer failures per 10,000 units. The Excel model turns that into rupees: plant volume and cost per failed unit are inputs you can change.

| | |
|---|---|
| ![Weekly yield](figures/01_weekly_yield.png) | ![p-chart](figures/02_p_chart_daily.png) |
| ![Fail rate by quartile](figures/04_fail_rate_by_quartile.png) | ![Operating window](figures/06_operating_window.png) |

![Control charts](figures/05_control_charts.png)

## How I did it

| Step | What | Where |
|---|---|---|
| 1 | Profiled the raw data and dropped 116 constant sensors and 28 that are mostly empty, keeping 446. No imputation. | `src/01_build_database.py` |
| 2 | Loaded everything into SQLite as a small star schema: `dim_unit`, `dim_sensor` and `fact_reading` (688k readings) | `sql/schema.sql` |
| 3 | Ran the yield queries: weekly yield with a running cumulative (window functions), a 7-day rolling fail rate, and shift and weekday splits. Then a change-point scan and a daily p-chart. | `sql/analysis_queries.sql`, `src/02_yield_analysis.py` |
| 4 | Compared failing and passing units with a Mann-Whitney test per sensor. I used the Benjamini-Hochberg correction because 440 tests will throw up false alarms, then re-tested inside each period and combined the results (Stouffer). | `src/03_sensor_screening.py` |
| 5 | Built I-MR control limits from passing stable-period units, compared out-of-control and in-control units (Fisher exact test), and tested the operating window on held-back data | `src/04_spc_and_business_case.py` |
| 6 | Built the Excel report, where yield numbers and the business case are live formulas | `src/05_excel_report.py` |

**Limitations.** The sensor names are anonymised, so I can't say what any of them physically measure. This is association, not cause: the next step in a real fab would be a designed experiment with the process engineers. The six sensors were chosen using the whole stable period, so the hold-out test checks the window limits rather than the sensor choice.

## What's in the repo

| File | |
|---|---|
| `notebooks/SECOM_yield_investigation.ipynb` | Walkthrough of the whole analysis |
| `reports/SECOM_Yield_Report.xlsx` | Summary, business case (₹ scenario), yield trend, sensor screening, control limits, operating window, unit-level data |
| `reports/SECOM_Yield_Pitch_Deck.pdf` / `.pptx` | 11-slide deck for a management audience |
| `reports/Executive_Summary.md` | One-page summary |
| `powerbi/POWERBI_BUILD_GUIDE.md` | Data model, DAX measures and page layout for the Power BI version |
| `sql/` | Schema and analysis queries |

## Running it

```bash
pip install -r requirements.txt
python run_all.py
```

This rebuilds the database, every CSV in `data/processed/`, the charts, the Excel report and the notebook.

## Tools

SQL (SQLite), Python (pandas, SciPy, Matplotlib, Seaborn), Excel, Power BI, Jupyter

---
Devangi Singh · [LinkedIn](https://www.linkedin.com/in/devangi-singh-b53743181) · Licence: MIT for the code and analysis; the SECOM data stays CC BY 4.0 with its authors.
