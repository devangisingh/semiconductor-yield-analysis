-- SECOM yield database (SQLite). Star schema: one row per unit, one row per sensor,
-- one row per (unit, sensor) reading. Missing readings are simply not stored.

DROP TABLE IF EXISTS fact_reading;
DROP TABLE IF EXISTS dim_unit;
DROP TABLE IF EXISTS dim_sensor;

CREATE TABLE dim_unit (
    unit_id     INTEGER PRIMARY KEY,      -- row number in the source file
    test_ts     TEXT    NOT NULL,         -- ISO time stamp of the line test
    test_date   TEXT    NOT NULL,
    test_week   TEXT    NOT NULL,         -- Monday of the week (YYYY-MM-DD)
    test_hour   INTEGER NOT NULL,
    shift       TEXT    NOT NULL,         -- A 06-14, B 14-22, C 22-06
    weekday     TEXT    NOT NULL,
    phase       TEXT    NOT NULL,         -- Ramp / Stable
    result      TEXT    NOT NULL,         -- PASS / FAIL
    is_fail     INTEGER NOT NULL          -- 1 = fail
);

CREATE TABLE dim_sensor (
    sensor_id    TEXT PRIMARY KEY,        -- S000 .. S589 (anonymised in the source)
    missing_pct  REAL    NOT NULL,
    distinct_values INTEGER NOT NULL,
    is_constant  INTEGER NOT NULL,
    kept         INTEGER NOT NULL,        -- 1 = used in the analysis
    drop_reason  TEXT
);

CREATE TABLE fact_reading (
    unit_id   INTEGER NOT NULL REFERENCES dim_unit(unit_id),
    sensor_id TEXT    NOT NULL REFERENCES dim_sensor(sensor_id),
    value     REAL    NOT NULL,
    PRIMARY KEY (unit_id, sensor_id)
);

CREATE INDEX idx_reading_sensor ON fact_reading(sensor_id);
