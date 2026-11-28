# Executive summary: why units fail on the SECOM line

**Scope.** Real production data from a semiconductor line: 1,567 units, 590 sensors, July to October 2008 (UCI SECOM).
**Question.** What drives line-test failures, and what should the plant monitor?

## Key numbers

| | |
|---|---|
| Overall yield | **93.4%** (104 fails) |
| Yield before / after 21 Aug 2008 | **85.5% → 95.6%** (statistically significant step change) |
| Sensors usable after cleaning | 446 of 590 (116 never change, 28 mostly empty) |
| Sensors linked to failures | **6** (S021, S200, S205, S333, S336, S477); a naive screen suggests 20 |
| Fails caught by standard 3-sigma charts | **7%** of stable-phase fails |
| Fail rate inside / outside the operating window | **1.3% / 5.7%** (on data the limits never saw) |

## What we found

1. **The line got better on 21 Aug.** Yield rose by about 10 points and stayed there. Shift and weekday make no difference to fail rates, so the problem is in the process, not the people.
2. **Most "suspect" sensors are false leads.** 17 of the 20 sensors that look linked to failures only changed along with the ramp-to-stable shift. Testing inside each period leaves six real candidates. That saves engineers from chasing 17 false leads.
3. **Failures happen inside the control limits.** On all six sensors, failing units read higher, but they rarely cross 3-sigma limits. Standard SPC alarms would have missed 93% of them.
4. **A tighter operating window works.** Units with all six sensors at or below their 75th percentile failed at about 1.3%, against 5.7% for the rest. This was checked on later data the limits never saw.

## Recommendations

| # | Action | Owner | Impact |
|---|---|---|---|
| 1 | Add a window alert at the 75th percentile for the six sensors, alongside 3-sigma | Process control | Earlier warning on drift |
| 2 | Run a designed experiment to confirm cause before changing recipes | Process engineering | Turns association into proof |
| 3 | Track "% of units inside the window" weekly, next to yield | Yield team | Leading KPI |
| 4 | Repair or retire the 144 unusable sensor channels | Equipment / data | Cleaner monitoring |

**Value.** If tuning brings a quarter of the outside-window units inside, yield rises about **0.8 points**, which means about **82 fewer fails per 10,000 units**. The Excel report converts this to rupees using plant volume and cost per failed unit, which you can set.

**Caveats.** The sensor names are anonymised, and the analysis shows association, not cause. The six sensors were chosen using the whole stable period, so the hold-out test validates the window limits, not the sensor selection.
