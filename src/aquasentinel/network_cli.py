"""python -m aquasentinel.network_cli network.inp --close P4 [--customers c.csv] [--hours 12] [--complaints J5,J6]
[--scada scada.csv] [--lang en|ur] [--out out]"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from . import network as N


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aquasentinel.network_cli")
    ap.add_argument("inp", type=Path)
    ap.add_argument("--close", default="", help="pipes or valves to close, comma separated")
    ap.add_argument("--customers", type=Path)
    ap.add_argument("--hours", type=float, default=12)
    ap.add_argument("--complaints", default="", help="junctions with no-water or low-pressure complaints")
    ap.add_argument("--scada", type=Path)
    ap.add_argument("--lang", default="en", choices=["en", "ur"])
    ap.add_argument("--out", type=Path, default=Path("out"))
    a = ap.parse_args(argv)
    net = N.read_inp(a.inp.read_text(encoding="utf-8"))
    closed = [x for x in a.close.split(",") if x]
    cust = list(csv.DictReader(open(a.customers, encoding="utf-8"))) if a.customers else []
    a.out.mkdir(parents=True, exist_ok=True)
    cut = N.cut_off(net, set(closed))
    sus = N.leak_suspects(net, [x for x in a.complaints.split(",") if x]) if a.complaints else []
    result = {
        "cut_off": cut,
        "pressure_before_m": N.pressures(net),
        "pressure_after_m": N.pressures(net, set(closed)),
        "affected": N.affected_customers(cust, cut),
        "tankers": N.tanker_plan(N.affected_customers(cust, cut), a.hours),
        "leak_suspects": sus,
    }
    if a.scada:
        result["scada_drops"] = [
            dict(d, time=d["time"].isoformat())
            for d in N.sudden_drops(N.read_scada(a.scada.read_text(encoding="utf-8")))
        ]
    (a.out / "incident.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    (a.out / "map.svg").write_text(N.map_svg(net, cut, [s["link"] for s in sus], closed), encoding="utf-8")
    rep = N.report(net, closed, cust, a.hours, a.lang)
    (a.out / "report.md").write_text(rep, encoding="utf-8")
    print(rep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
