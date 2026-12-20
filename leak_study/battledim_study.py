"""Leak detection on the BattLeDIM L-Town SCADA data (Vrachimis et al., 2020; Zenodo 4017659, CC BY 4.0).

Question: a utility watches night-time flow and pressure for new leaks. A detector fitted once, before
deployment, keeps alarming after the first leak it sees, so it cannot announce the next one. A detector that
re-fits its baseline on recent weeks can announce new leaks, but it also learns slow leaks into its baseline.
Which baseline window finds the most 2019 leaks, how fast, and at what false-alarm cost?

Data: 5-minute SCADA pressures (33 sensors) and flows (3 meters) for 2018 and 2019, and the leak flow of
every leaking pipe (published after the competition). Each day is summarised by its 02:00-05:00 mean, when
demand is lowest and leaks are most visible.

Detectors (each scores one day, using only earlier days):
  mnf       night inflow (sum of the three flow meters) against its baseline mean and spread
  pressure  ridge regression of each night pressure on night flows and weekday, mean squared z-residual
  combined  mean of the two scores after each is scaled by its own baseline threshold
Baselines:
  frozen    fitted once on the last 28 days of 2018 and never refitted
  rolling-W refitted every 7 days on the W days before (W = 14, 28, 56), no labels used
Alarm: the score exceeds the baseline's 99th percentile on 2 consecutive days. The alarm fires on the
second day (its onset). A 2019 leak counts as detected if an onset falls within 30 days of its start (or before
the leak ends, if sooner). Onsets that match no leak are false alarms.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import urllib.request

import numpy as np
import pandas as pd

ZENODO = "https://zenodo.org/records/4017659/files/{}?download=1"
FILES = [f"{y}_{k}.csv" for y in (2018, 2019) for k in ("SCADA_Pressures", "SCADA_Flows", "Leakages")]
NIGHT = (2, 5)  # hours [2, 5)
Q = 0.99
PERSIST = 2
MATCH_DAYS = 30
STEP = 7
WINDOWS = (14, 28, 56)
DETECTORS = ("mnf", "pressure", "combined")
RIDGE = 1.0


# ---------------------------------------------------------------- data
def download(data_dir: str) -> None:
    os.makedirs(data_dir, exist_ok=True)
    for f in FILES:
        p = os.path.join(data_dir, f)
        if not os.path.exists(p) or os.path.getsize(p) < 1000:
            print("downloading", f, flush=True)
            urllib.request.urlretrieve(ZENODO.format(f), p)


def read_scada(path: str) -> pd.DataFrame:
    """Read a BattLeDIM CSV: ';' or ',' separated, decimal comma or point, first column the timestamp."""
    with open(path, encoding="utf-8-sig") as fh:
        head = fh.readline()
        sample = fh.readline()
    sep = ";" if head.count(";") > head.count(",") else ","
    decimal = "," if sep == ";" and "," in sample else "."
    df = pd.read_csv(path, sep=sep, decimal=decimal)
    tcol = df.columns[0]
    df[tcol] = pd.to_datetime(df[tcol])
    df = df.set_index(tcol).sort_index()
    df.index.name = "time"
    return df.apply(pd.to_numeric, errors="coerce")


def night_daily(df: pd.DataFrame) -> pd.DataFrame:
    h = df.index.hour
    night = df[(h >= NIGHT[0]) & (h < NIGHT[1])]
    return night.groupby(night.index.normalize()).mean()


def leak_events(leaks: pd.DataFrame, year_start: pd.Timestamp) -> pd.DataFrame:
    """One row per pipe that leaks: start, end, peak flow, onset type. Leaks already running at the first
    timestamp are marked pre-existing."""
    rows = []
    first = leaks.index[0]
    for pipe in leaks.columns:
        s = leaks[pipe].fillna(0)
        on = s[s > 0]
        if on.empty:
            continue
        start, end = on.index[0], on.index[-1]
        peak = float(on.max())
        reach = on[on >= 0.9 * peak].index[0]
        rows.append(
            {
                "pipe": pipe,
                "start": start,
                "end": end,
                "peak_m3h": peak,
                "kind": "abrupt" if (reach - start) <= pd.Timedelta(days=1) else "incipient",
                "pre_existing": bool(start <= first),
                "flow_at": s,
            }
        )
    ev = pd.DataFrame(rows)
    return ev


# ---------------------------------------------------------------- baselines and scores
def _design(flows: pd.DataFrame) -> np.ndarray:
    dow = np.zeros((len(flows), 6))
    for i, d in enumerate(flows.index.dayofweek):
        if d < 6:
            dow[i, d] = 1.0
    return np.column_stack([np.ones(len(flows)), flows.to_numpy(float), dow])


class Baseline:
    def __init__(self, P: pd.DataFrame, F: pd.DataFrame):
        inflow = F.sum(axis=1).to_numpy(float)
        self.mu, self.sd = float(inflow.mean()), float(inflow.std(ddof=1) or 1e-6)
        X = _design(F)
        self.fmu = X[:, 1 : 1 + F.shape[1]].mean(0)
        self.fsd = X[:, 1 : 1 + F.shape[1]].std(0) + 1e-9
        X = self._scale(X, F.shape[1])
        Y = P.to_numpy(float)
        A = X.T @ X + RIDGE * np.eye(X.shape[1])
        A[0, 0] -= RIDGE
        self.B = np.linalg.solve(A, X.T @ Y)
        R = Y - X @ self.B
        self.rsd = R.std(0, ddof=1) + 1e-9
        s_m, s_p = self._raw(P, F)
        self.t_m = float(np.quantile(s_m, Q))
        self.t_p = float(np.quantile(s_p, Q))
        self.t_c = float(np.quantile(0.5 * (s_m / self.t_m + s_p / self.t_p), Q))

    def _scale(self, X, k):
        X = X.copy()
        X[:, 1 : 1 + k] = (X[:, 1 : 1 + k] - self.fmu) / self.fsd
        return X

    def _raw(self, P, F):
        inflow = F.sum(axis=1).to_numpy(float)
        s_m = (inflow - self.mu) / self.sd
        X = self._scale(_design(F), F.shape[1])
        z = (P.to_numpy(float) - X @ self.B) / self.rsd
        s_p = np.nanmean(z**2, axis=1)
        return s_m, s_p

    def ratios(self, P, F) -> dict:
        """Score divided by threshold: above 1 means the day exceeds the baseline's 99th percentile."""
        s_m, s_p = self._raw(P, F)
        r_m, r_p = s_m / self.t_m, s_p / self.t_p
        return {"mnf": r_m, "pressure": r_p, "combined": 0.5 * (r_m + r_p) / self.t_c}


def daily_ratios(P: pd.DataFrame, F: pd.DataFrame, test_days: pd.DatetimeIndex, window: int | None) -> pd.DataFrame:
    """Ratios for each test day. window=None: frozen on the 28 days before the first test day."""
    out = []
    t0 = test_days[0]
    if window is None:
        tr = P.index[(P.index < t0) & (P.index >= t0 - pd.Timedelta(days=28))]
        bl = Baseline(P.loc[tr], F.loc[tr])
        r = bl.ratios(P.loc[test_days], F.loc[test_days])
        return pd.DataFrame(r, index=test_days)
    for k in range(0, len(test_days), STEP):
        chunk = test_days[k : k + STEP]
        tr = P.index[(P.index < chunk[0]) & (P.index >= chunk[0] - pd.Timedelta(days=window))]
        bl = Baseline(P.loc[tr], F.loc[tr])
        out.append(pd.DataFrame(bl.ratios(P.loc[chunk], F.loc[chunk]), index=chunk))
    return pd.concat(out)


def onsets(ratio: pd.Series) -> list:
    above = (ratio > 1.0).to_numpy()
    run, res, on = 0, [], False
    for i, a in enumerate(above):
        run = run + 1 if a else 0
        if run >= PERSIST and not on:
            res.append(ratio.index[i])  # the day the alarm fires
            on = True
        if not a:
            on = False
    return res


# ---------------------------------------------------------------- evaluation
def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def evaluate(on: list, events: pd.DataFrame, days: pd.DatetimeIndex) -> dict:
    ev = events[~events.pre_existing].copy()
    used = set()
    det, delay, flow_at = [], [], []
    for _, e in ev.iterrows():
        lo = e.start.normalize()
        hi = min(e.end.normalize(), lo + pd.Timedelta(days=MATCH_DAYS))
        hit = [o for o in on if lo <= o <= hi]
        if hit:
            o = hit[0]
            used.add(o)
            det.append(1)
            delay.append((o - lo).days)
            fa = e.flow_at[(e.flow_at.index >= o) & (e.flow_at.index < o + pd.Timedelta(days=1))]
            flow_at.append(float(fa.mean()) if len(fa) else float("nan"))
        else:
            det.append(0)
            delay.append(float("nan"))
            flow_at.append(float("nan"))
    ev["detected"], ev["delay_d"], ev["flow_at_det"] = det, delay, flow_at
    n, k = len(ev), int(sum(det))
    false = [o for o in on if o not in used]
    months = len(days) / 30.44
    by = {}
    for name, sub in [("abrupt", ev[ev.kind == "abrupt"]), ("incipient", ev[ev.kind == "incipient"])]:
        by[name] = {"n": int(len(sub)), "detected": int(sub.detected.sum())}
    terc = ev.peak_m3h.quantile([1 / 3, 2 / 3]).to_numpy()
    for name, m in [
        ("small", ev.peak_m3h <= terc[0]),
        ("medium", (ev.peak_m3h > terc[0]) & (ev.peak_m3h <= terc[1])),
        ("large", ev.peak_m3h > terc[1]),
    ]:
        by[name] = {"n": int(m.sum()), "detected": int(ev[m].detected.sum())}
    lo, hi = wilson(k, n)
    return {
        "events": n,
        "detected": k,
        "detection_rate": k / n if n else float("nan"),
        "detection_ci": [lo, hi],
        "median_delay_days": float(np.nanmedian(delay)) if k else float("nan"),
        "median_leak_flow_at_detection_m3h": float(np.nanmedian(flow_at)) if k else float("nan"),
        "onsets": len(on),
        "false_onsets": len(false),
        "false_onsets_per_month": len(false) / months,
        "by_group": by,
        "per_event": ev[["pipe", "start", "kind", "peak_m3h", "detected", "delay_d", "flow_at_det"]]
        .assign(start=lambda d: d.start.astype(str))
        .to_dict("records"),
    }


# ---------------------------------------------------------------- main
def load(data_dir: str):
    P = pd.concat([night_daily(read_scada(os.path.join(data_dir, f"{y}_SCADA_Pressures.csv"))) for y in (2018, 2019)])
    F = pd.concat([night_daily(read_scada(os.path.join(data_dir, f"{y}_SCADA_Flows.csv"))) for y in (2018, 2019)])
    P, F = P.dropna(axis=1, how="all"), F.dropna(axis=1, how="all")
    idx = P.index.intersection(F.index)
    P, F = P.loc[idx].interpolate(limit_direction="both"), F.loc[idx].interpolate(limit_direction="both")
    leaks19 = read_scada(os.path.join(data_dir, "2019_Leakages.csv"))
    return P, F, leaks19


def run(P, F, leaks19, out: str) -> dict:
    os.makedirs(out, exist_ok=True)
    test = P.index[P.index.year == 2019]
    events = leak_events(leaks19, test[0])
    res = {
        "design": {
            "night_hours": NIGHT,
            "quantile": Q,
            "persist_days": PERSIST,
            "match_days": MATCH_DAYS,
            "refit_every_days": STEP,
            "windows": list(WINDOWS),
            "pressure_sensors": int(P.shape[1]),
            "flow_meters": int(F.shape[1]),
        },
        "leaks_2019": {
            "total": int(len(events)),
            "pre_existing": int(events.pre_existing.sum()),
            "new": int((~events.pre_existing).sum()),
            "abrupt_new": int(((~events.pre_existing) & (events.kind == "abrupt")).sum()),
        },
        "results": {},
    }
    ratios_all = {}
    for w in [None, *WINDOWS]:
        name = "frozen" if w is None else f"rolling-{w}"
        R = daily_ratios(P, F, test, w)
        ratios_all[name] = R
        for d in DETECTORS:
            r = evaluate(onsets(R[d]), events, test)
            res["results"][f"{name}|{d}"] = r
            print(
                f"{name:11s} {d:9s} detected {r['detected']}/{r['events']} "
                f"delay {r['median_delay_days']} false/month {r['false_onsets_per_month']:.2f}",
                flush=True,
            )
    pd.concat({k: v for k, v in ratios_all.items()}, axis=1).to_csv(os.path.join(out, "daily_ratios.csv"))
    with open(os.path.join(out, "summary.json"), "w") as fh:
        json.dump(res, fh, indent=1, default=str)
    return res


def main():
    global NIGHT, Q, PERSIST
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="battledim_data")
    ap.add_argument("--out", default="leak_study/results")
    ap.add_argument("--no-download", action="store_true")
    ap.add_argument("--night", type=int, nargs=2, default=list(NIGHT), help="night hours [start, end)")
    ap.add_argument("--quantile", type=float, default=Q)
    ap.add_argument("--persist", type=int, default=PERSIST)
    a = ap.parse_args()
    NIGHT, Q, PERSIST = tuple(a.night), a.quantile, a.persist
    if not a.no_download:
        download(a.data)
    P, F, L = load(a.data)
    print("night days", len(P), "pressure sensors", P.shape[1], "flow meters", F.shape[1], flush=True)
    run(P, F, L, a.out)


if __name__ == "__main__":
    main()
