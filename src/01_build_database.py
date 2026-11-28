"""
01_build_database.py
Loads the raw SECOM files, profiles data quality, and builds a SQLite star schema:

    dim_unit      1 row per production unit (time stamp, shift, phase, PASS/FAIL)
    dim_sensor    1 row per sensor (missing %, constant?, kept or dropped and why)
    fact_reading  1 row per non-missing reading of a kept sensor

Data quality rules
    * sensors with a single value (constant) carry no information        -> dropped
    * sensors missing in more than 50% of units                           -> dropped
    * remaining missing values stay missing (no imputation): every test
      below works on the readings that exist

Run:  python src/01_build_database.py
"""

import numpy as np
import pandas as pd
from common import RAW, PROC, ROOT, MAX_MISSING, STABLE_FROM, connect


def load_raw():
    X = pd.read_csv(RAW / "secom.data", sep=" ", header=None)
    X.columns = [f"S{i:03d}" for i in range(X.shape[1])]
    lab = pd.read_csv(RAW / "secom_labels.data", sep=" ", header=None, names=["label", "ts"])
    lab["ts"] = pd.to_datetime(lab["ts"], format="%d/%m/%Y %H:%M:%S")
    assert len(X) == len(lab) == 1567, "unexpected row count, check the raw files"
    return X, lab


def build_units(lab):
    u = pd.DataFrame({"unit_id": np.arange(1, len(lab) + 1)})
    u["test_ts"] = lab["ts"].dt.strftime("%Y-%m-%d %H:%M:%S")
    u["test_date"] = lab["ts"].dt.strftime("%Y-%m-%d")
    u["test_week"] = (lab["ts"] - pd.to_timedelta(lab["ts"].dt.dayofweek, unit="D")).dt.strftime("%Y-%m-%d")
    u["test_hour"] = lab["ts"].dt.hour
    u["shift"] = np.select([u.test_hour.between(6, 13), u.test_hour.between(14, 21)],
                           ["A (06-14)", "B (14-22)"], "C (22-06)")
    u["weekday"] = lab["ts"].dt.day_name()
    u["phase"] = np.where(lab["ts"] < STABLE_FROM, "Ramp", "Stable")
    u["is_fail"] = (lab["label"] == 1).astype(int)
    u["result"] = np.where(u.is_fail == 1, "FAIL", "PASS")
    return u


def build_sensors(X):
    s = pd.DataFrame({
        "sensor_id": X.columns,
        "missing_pct": (X.isna().mean() * 100).round(2).values,
        "distinct_values": X.nunique().values,
    })
    s["is_constant"] = (s.distinct_values <= 1).astype(int)
    s["drop_reason"] = np.select(
        [s.is_constant == 1, s.missing_pct > MAX_MISSING * 100],
        ["constant value", f"missing in more than {int(MAX_MISSING * 100)}% of units"], None)
    s["kept"] = s.drop_reason.isna().astype(int)
    return s


def main():
    X, lab = load_raw()
    units = build_units(lab)
    sensors = build_sensors(X)
    kept = sensors.loc[sensors.kept == 1, "sensor_id"].tolist()

    long = X[kept].copy()
    long.insert(0, "unit_id", units.unit_id.values)
    long = long.melt(id_vars="unit_id", var_name="sensor_id", value_name="value").dropna()

    con = connect()
    con.executescript((ROOT / "sql" / "schema.sql").read_text())
    units[["unit_id", "test_ts", "test_date", "test_week", "test_hour", "shift", "weekday",
           "phase", "result", "is_fail"]].to_sql("dim_unit", con, if_exists="append", index=False)
    sensors[["sensor_id", "missing_pct", "distinct_values", "is_constant", "kept", "drop_reason"]] \
        .to_sql("dim_sensor", con, if_exists="append", index=False)
    long.to_sql("fact_reading", con, if_exists="append", index=False, chunksize=50_000)
    con.commit()
    con.close()

    dq = pd.Series({
        "Production units": len(units),
        "Failed units": int(units.is_fail.sum()),
        "Sensors in source": X.shape[1],
        "Missing readings in source": int(X.isna().sum().sum()),
        "Constant sensors (dropped)": int(sensors.is_constant.sum()),
        f"Sensors >{int(MAX_MISSING * 100)}% missing (dropped)": int(((sensors.missing_pct > MAX_MISSING * 100)
                                                                      & (sensors.is_constant == 0)).sum()),
        "Sensors kept for analysis": len(kept),
        "Readings loaded to fact_reading": len(long),
    }, name="value")
    dq.to_csv(PROC / "data_quality_summary.csv", header=True, index_label="check")
    sensors.to_csv(PROC / "sensor_profile.csv", index=False)
    units.to_csv(PROC / "units.csv", index=False)
    print(dq.to_string())


if __name__ == "__main__":
    main()
