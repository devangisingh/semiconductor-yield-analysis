-- Analysis queries on the SECOM yield database (SQLite).
-- Each query starts with a "-- name:" line; src/02_yield_analysis.py runs them all
-- and saves each result to data/processed/sql_<name>.csv

-- name: yield_overall
SELECT COUNT(*)                                   AS units,
       SUM(is_fail)                               AS fails,
       ROUND(100.0 * (1 - AVG(is_fail)), 2)       AS yield_pct
FROM dim_unit;

-- name: yield_by_phase
SELECT phase,
       MIN(test_date)                             AS first_day,
       MAX(test_date)                             AS last_day,
       COUNT(*)                                   AS units,
       SUM(is_fail)                               AS fails,
       ROUND(100.0 * (1 - AVG(is_fail)), 2)       AS yield_pct
FROM dim_unit
GROUP BY phase
ORDER BY first_day;

-- name: yield_by_week
-- weekly yield plus cumulative yield to date (window functions)
WITH w AS (
    SELECT test_week,
           CASE WHEN MIN(phase) = MAX(phase) THEN MIN(phase) ELSE 'Change week' END AS phase,
           COUNT(*)     AS units,
           SUM(is_fail) AS fails
    FROM dim_unit
    GROUP BY test_week
)
SELECT test_week, phase, units, fails,
       ROUND(100.0 * (units - fails) / units, 2)                                   AS yield_pct,
       SUM(units) OVER (ORDER BY test_week)                                         AS cum_units,
       ROUND(100.0 * (SUM(units - fails) OVER (ORDER BY test_week))
                   / SUM(units) OVER (ORDER BY test_week), 2)                       AS cum_yield_pct
FROM w
ORDER BY test_week;

-- name: yield_by_day
-- daily counts and a 7-day rolling fail rate, input for the p-chart
WITH d AS (
    SELECT test_date, phase, COUNT(*) AS units, SUM(is_fail) AS fails
    FROM dim_unit
    GROUP BY test_date, phase
)
SELECT test_date, phase, units, fails,
       ROUND(1.0 * fails / units, 4)                                                AS fail_rate,
       ROUND(1.0 * SUM(fails) OVER (ORDER BY test_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)
                 / SUM(units) OVER (ORDER BY test_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 4)
                                                                                    AS fail_rate_7d
FROM d
ORDER BY test_date;

-- name: yield_by_shift
SELECT shift, COUNT(*) AS units, SUM(is_fail) AS fails,
       ROUND(100.0 * (1 - AVG(is_fail)), 2) AS yield_pct
FROM dim_unit
GROUP BY shift
ORDER BY shift;

-- name: yield_by_weekday
SELECT weekday, COUNT(*) AS units, SUM(is_fail) AS fails,
       ROUND(100.0 * (1 - AVG(is_fail)), 2) AS yield_pct
FROM dim_unit
GROUP BY weekday
ORDER BY CASE weekday WHEN 'Monday' THEN 1 WHEN 'Tuesday' THEN 2 WHEN 'Wednesday' THEN 3
                      WHEN 'Thursday' THEN 4 WHEN 'Friday' THEN 5 WHEN 'Saturday' THEN 6 ELSE 7 END;

-- name: sensor_data_quality
SELECT COALESCE(drop_reason, 'kept for analysis') AS status,
       COUNT(*)                                     AS sensors,
       ROUND(AVG(missing_pct), 1)                   AS avg_missing_pct
FROM dim_sensor
GROUP BY status
ORDER BY sensors DESC;

-- name: worst_days
-- days with the most failures, with the share of that day's units
SELECT test_date, phase, COUNT(*) AS units, SUM(is_fail) AS fails,
       ROUND(100.0 * AVG(is_fail), 1) AS fail_pct
FROM dim_unit
GROUP BY test_date, phase
HAVING SUM(is_fail) >= 3
ORDER BY fails DESC, test_date
LIMIT 10;

-- name: key_sensor_pass_fail
-- average reading of the six confirmed sensors, split by phase and result
SELECT r.sensor_id, u.phase, u.result,
       COUNT(*)                 AS readings,
       ROUND(AVG(r.value), 3)   AS avg_value,
       ROUND(MIN(r.value), 3)   AS min_value,
       ROUND(MAX(r.value), 3)   AS max_value
FROM fact_reading r
JOIN dim_unit u USING (unit_id)
WHERE r.sensor_id IN ('S021', 'S200', 'S205', 'S333', 'S336', 'S477')
GROUP BY r.sensor_id, u.phase, u.result
ORDER BY r.sensor_id, u.phase, u.result;
