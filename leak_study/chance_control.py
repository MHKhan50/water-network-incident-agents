"""Chance control for the BattLeDIM leak study.

A detector that alarms about once a month will "find" most leaks within 30 days by luck. This script asks how
many leaks each detector would find if its alarms were moved in time at random: it shifts the whole list of
alarm days circularly by every possible offset (keeping the number and spacing of alarms) and counts the leaks
found each time. The p-value is the share of shifts that find at least as many leaks as the real alarms.

Input: a results folder written by battledim_study.py (summary.json and daily_ratios.csv).
Output: chance.json and leak_vs_chance.png in the same folder.
"""

import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import battledim_study as bs  # noqa: E402

WINDOWS = (7, 30)


def found(onsets: np.ndarray, starts: np.ndarray, days: int) -> tuple[int, list]:
    hit, delays = 0, []
    for st in starts:
        h = onsets[(onsets >= st) & (onsets <= st + days)]
        if len(h):
            hit += 1
            delays.append(int(h[0] - st))
    return hit, delays


def analyse(folder: str) -> dict:
    s = json.load(open(os.path.join(folder, "summary.json")))
    bs.PERSIST = int(s["design"]["persist_days"])  # use the alarm rule of that run
    R = pd.read_csv(os.path.join(folder, "daily_ratios.csv"), header=[0, 1], index_col=0, parse_dates=True)
    days = R.index
    pos = {d: i for i, d in enumerate(days)}
    ev = pd.DataFrame(next(iter(s["results"].values()))["per_event"])
    starts = np.array([pos[pd.Timestamp(t).normalize()] for t in ev.start])
    n = len(days)
    out = {"events": int(len(starts)), "days": n, "results": {}}
    for base, det in R.columns:
        on = np.array([pos[o] for o in bs.onsets(R[(base, det)])])
        row = {"alarms": int(len(on))}
        for w in WINDOWS:
            k, dl = found(on, starts, w)
            chance = np.array([found((on + sh) % n, starts, w)[0] for sh in range(1, n)])
            row[f"w{w}"] = {
                "found": k,
                "chance_mean": float(chance.mean()),
                "chance_p95": float(np.quantile(chance, 0.95)),
                "p_value": float((chance >= k).mean()),
                "median_delay_days": float(np.median(dl)) if dl else None,
            }
        out["results"][f"{base}|{det}"] = row
    json.dump(out, open(os.path.join(folder, "chance.json"), "w"), indent=1)
    return out


def figure(out: dict, path: str, w: int = 7):
    keys = list(out["results"])
    obs = [out["results"][k][f"w{w}"]["found"] for k in keys]
    ch = [out["results"][k][f"w{w}"]["chance_mean"] for k in keys]
    hi = [out["results"][k][f"w{w}"]["chance_p95"] for k in keys]
    x = np.arange(len(keys))
    fig, ax = plt.subplots(figsize=(12, 4.4))
    ax.bar(x - 0.2, obs, 0.4, color="#1f5fbf", label="Leaks found", edgecolor="white", linewidth=1)
    ax.bar(
        x + 0.2,
        ch,
        0.4,
        color="#f2c12e",
        label="Expected by chance (alarms shifted in time)",
        edgecolor="white",
        linewidth=1,
    )
    ax.scatter(x + 0.2, hi, marker="_", s=300, color="#d62728", label="Chance, 95th percentile", zorder=3)
    lab = {"mnf": "inflow", "pressure": "pressure", "combined": "combined"}
    ax.set_xticks(x)
    ax.set_xticklabels(
        [f"{k.split('|')[0].replace('rolling-', 'refit ')}\n{lab[k.split('|')[1]]}" for k in keys], fontsize=8
    )
    ax.set_ylabel(f"Leaks found within {w} days (of {out['events']})")
    ax.set_title(f"New 2019 leaks found within {w} days of starting, against chance")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.3)
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=160)


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else "leak_study/results"
    o = analyse(folder)
    figure(o, os.path.join(folder, "leak_vs_chance.png"))
    for k, r in o["results"].items():
        print(
            k,
            r["alarms"],
            {
                w: (r[f"w{w}"]["found"], round(r[f"w{w}"]["chance_mean"], 1), round(r[f"w{w}"]["p_value"], 3))
                for w in WINDOWS
            },
        )
