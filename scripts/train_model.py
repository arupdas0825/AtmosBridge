"""Forecast measured PM2.5 twelve hours ahead from hourly observations."""
import argparse
import hashlib
import json
import platform
import time
from pathlib import Path
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import xgboost as xgb

FEATURES = ["base_pm25", "temperature"]


def prepare(raw):
    frame = raw.rename(columns={"pm2.5": "base_pm25", "TEMP": "temperature"}).copy()
    frame.index = pd.to_datetime(frame[["year", "month", "day", "hour"]])
    if not frame.index.is_unique:
        raise ValueError("Expected one station and unique hourly timestamps")
    frame = frame[FEATURES].astype(float).sort_index()
    frame = frame.replace([np.inf, -np.inf], np.nan)
    frame.loc[frame.base_pm25 < 0, "base_pm25"] = np.nan
    # Shift timestamps, not rows. Missing observations must not change the horizon.
    frame["target"] = frame.base_pm25.shift(freq="-12h")
    return frame.dropna()


def split(frame):
    cutoff = frame.index[int(len(frame)*0.8)]
    return frame[frame.index + pd.Timedelta(hours=12) < cutoff], frame[frame.index >= cutoff]


def metrics(actual, predicted):
    residual = np.asarray(actual) - np.asarray(predicted)
    return {"mae": float(np.mean(abs(residual))),
            "rmse": float(np.sqrt(np.mean(residual**2)))}


def ridge(train, test, penalty=1.0):
    # Center features and response to leave the intercept unpenalized.
    x = train[FEATURES].to_numpy()
    mean = x.mean(axis=0)
    scale = x.std(axis=0)
    scale[scale == 0] = 1
    z = (x - mean) / scale
    y = train.target.to_numpy()
    beta = np.linalg.solve(z.T @ z + penalty*np.eye(z.shape[1]), z.T @ (y-y.mean()))
    return y.mean() + ((test[FEATURES].to_numpy()-mean)/scale) @ beta


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("csv", type=Path)
    parser.add_argument("--source", required=True, help="Public station and dataset identifier")
    parser.add_argument("--runs", type=Path, default=Path("runs"))
    args = parser.parse_args()
    start = time.monotonic()
    raw = pd.read_csv(args.csv)
    data = prepare(raw)
    if len(data) < 500:
        raise ValueError("Need at least 500 complete forecast pairs")
    train, test = split(data)
    if len(train) < 250:
        raise ValueError("Insufficient training history after embargo")
    params = dict(n_estimators=120, max_depth=4, learning_rate=0.05, random_state=42, n_jobs=2)
    model = xgb.XGBRegressor(**params).fit(train[FEATURES], train.target)
    model.get_booster().set_attr(target="observed_pm25_12h")
    results = {name: metrics(test.target, pred) for name, pred in {
        "persistence": test.base_pm25, "ridge": ridge(train, test),
        "xgboost": model.predict(test[FEATURES])}.items()}
    run = args.runs / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run.mkdir(parents=True)
    model.save_model(run / "model.json")
    report = dict(source=args.source, sha256=hashlib.sha256(args.csv.read_bytes()).hexdigest(),
                  python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__,
                  xgboost=xgb.__version__, params=params, features=FEATURES, horizon_hours=12,
                  raw_count=len(raw), train_count=len(train), test_count=len(test),
                  last_train=str(train.index.max()), first_test=str(test.index.min()),
                  seconds=time.monotonic()-start, scores=results)
    output = json.dumps(report, indent=2, allow_nan=False)
    (run / "metrics.json").write_text(output)
    print(output)


if __name__ == "__main__":
    main()
