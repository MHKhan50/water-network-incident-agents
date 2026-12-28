"""Minimum night flow check for one meter: a small utility, a housing society, a factory or a farm.

    python -m aquasentinel.nightflow meter.csv [--night 2-5] [--window 28] [--k 4] [--price 0.5]
    meter.csv: time,flow   (flow in m3/h; any logging interval; more columns are ignored)

At night almost nobody uses water, so the lowest flow of the night is mostly leakage. For each day the tool takes
the median flow in the night window and compares it with the previous `--window` days (median and MAD, a robust
spread): a day is flagged when it is more than `--k` MADs above, two nights in a row. It reports the excess flow,
the water lost per day and, with `--price`, its cost.

What the study (README, BattLeDIM section) means for this tool: night summaries catch a leak only when it is large
compared with normal night variation, and a detector that alarms often finds leaks by luck. So every flag is a
"check this" with its size, not a leak found, and the report states how many flags the same rule gives on the
quiet reference period (its false-alarm rate) so the reader can judge them.
"""

from __future__ import annotations

import argparse
import csv
import statistics as st
from collections import defaultdict
from datetime import datetime
from typing import Dict, List


def read(path: str) -> Dict[str, List[float]]:
    """Night samples per date: {date: [(hour, flow), ...]}"""
    days = defaultdict(list)
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            t = datetime.fromisoformat(r["time"].strip().replace("Z", ""))
            days[t.date().isoformat()].append((t.hour + t.minute / 60, float(r["flow"])))
    return dict(sorted(days.items()))


def night_medians(days, start: float = 2, end: float = 5) -> Dict[str, float]:
    out = {}
    for d, xs in days.items():
        night = [f for h, f in xs if start <= h < end]
        if len(night) >= 3:
            out[d] = st.median(night)
    return out


def check(nm: Dict[str, float], window: int = 28, k: float = 4.0, persist: int = 2) -> List[Dict]:
    ds = list(nm)
    rows, run = [], 0
    for i, d in enumerate(ds):
        past = [nm[x] for x in ds[max(0, i - window) : i]]
        if len(past) < 7:
            continue
        med = st.median(past)
        mad = st.median([abs(x - med) for x in past]) or 0.05 * max(med, 1e-6)
        z = (nm[d] - med) / (1.4826 * mad)
        run = run + 1 if z > k else 0
        rows.append(
            {
                "date": d,
                "night_flow": round(nm[d], 3),
                "baseline": round(med, 3),
                "z": round(z, 1),
                "excess_m3h": round(max(0.0, nm[d] - med), 3),
                "flag": run >= persist,
            }
        )
    return rows


def report(rows: List[Dict], price: float = 0.0, ref_days: int = 0) -> str:
    flags = [r for r in rows if r["flag"]]
    out = [f"{len(rows)} nights checked, {len(flags)} flagged."]
    if ref_days:
        ref = rows[:ref_days]
        fa = sum(r["flag"] for r in ref)
        out.append(f"False-alarm check: the same rule flags {fa} of the first {len(ref)} nights (treated as normal).")
    for r in flags:
        lost = r["excess_m3h"] * 24
        line = (
            f"- {r['date']}: night flow {r['night_flow']} m3/h vs usual {r['baseline']} "
            f"(+{r['excess_m3h']} m3/h, about {lost:.0f} m3/day"
        )
        line += f", about {lost * price:.0f} per day at {price}/m3)" if price else ")"
        out.append(line)
    if flags:
        out.append(
            "Check these nights: walk the main lines, read sub-meters, listen at valves. A flag is a "
            "reason to look, not a confirmed leak."
        )
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="aquasentinel nightflow")
    ap.add_argument("meter")
    ap.add_argument("--night", default="2-5", help="night window in hours, e.g. 2-5")
    ap.add_argument("--window", type=int, default=28)
    ap.add_argument("--k", type=float, default=4.0)
    ap.add_argument("--price", type=float, default=0.0, help="cost per m3, for the loss estimate")
    ap.add_argument("--reference-days", type=int, default=0, help="first N checked nights are known normal")
    a = ap.parse_args(argv)
    s, e = (float(x) for x in a.night.split("-"))
    rows = check(night_medians(read(a.meter), s, e), a.window, a.k)
    print(report(rows, a.price, a.reference_days))
    return rows


if __name__ == "__main__":
    main()
