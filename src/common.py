"""Shared paths, settings and loaders for the SECOM yield project."""

from pathlib import Path
import sqlite3
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
FIG = ROOT / "figures"
DB = PROC / "secom.db"
for p in (PROC, FIG):
    p.mkdir(parents=True, exist_ok=True)

# Analysis settings (documented in the README)
MAX_MISSING = 0.50            # drop sensors missing in more than 50% of units
STABLE_FROM = "2008-08-21"    # start of the stable phase: the change point found by the scan in 02_yield_analysis
FDR = 0.05                    # false discovery rate for sensor screening
KEY_SENSORS = ["S021", "S200", "S205", "S333", "S336", "S477"]   # confirmed in 03_sensor_screening (asserted there)

# Colours: builds/series and fixed status colours
BLUE, ORANGE, TEAL, YELLOW = "#257de0", "#f47230", "#00b894", "#f2a600"
RED, GREY, TEXT, MUTED = "#dc3c3d", "#b5b5b5", "#191919", "#666666"


def connect():
    return sqlite3.connect(DB)


def query(sql, **params):
    with connect() as con:
        return pd.read_sql_query(sql, con, params=params)


def units():
    return query("SELECT * FROM dim_unit ORDER BY unit_id", )


def wide_sensors(sensor_ids=None):
    """Sensor readings as a unit x sensor table (from the long fact table)."""
    sql = "SELECT unit_id, sensor_id, value FROM fact_reading"
    if sensor_ids:
        sql += " WHERE sensor_id IN (%s)" % ",".join(f"'{s}'" for s in sensor_ids)
    df = query(sql)
    return df.pivot(index="unit_id", columns="sensor_id", values="value").sort_index()
