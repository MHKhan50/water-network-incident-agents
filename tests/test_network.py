import csv
import json
from datetime import datetime
from pathlib import Path

from aquasentinel import network as N
from aquasentinel.network_cli import main

X = Path(__file__).resolve().parents[1] / "examples" / "network"
NET = N.read_inp((X / "town.inp").read_text())
CUST = list(csv.DictReader(open(X / "customers.csv")))


def test_read_and_isolate():
    assert len(NET.junctions) == 6 and "R1" in NET.sources and NET.valves["V1"]["a"] == "J2"
    assert N.cut_off(NET, {"P4"}) == []  # J4 side still fed through valve V1 via J6
    assert N.cut_off(NET, {"P4", "V1"}) == ["J4", "J5", "J6"]
    assert N.cut_off(NET, {"P3"}) == ["J3"]


def test_pressure_estimate_drops_downstream():
    p = N.pressures(NET)
    assert all(v is not None and v > 0 for v in p.values())
    assert p["J1"] > p["J5"]
    after = N.pressures(NET, {"P4", "V1"})
    assert after["J5"] is None and after["J1"] >= p["J1"]


def test_leak_scada_quality():
    sus = N.leak_suspects(NET, ["J5"])
    assert sus[0]["link"] == "P5" and sus[0]["score"] == 1.0
    drops = N.sudden_drops(N.read_scada((X / "scada.csv").read_text()))
    assert [d["sensor"] for d in drops] == ["PS-J4"]
    q = N.quality(
        [{"site": "Tap 3", "parameter": "E. coli", "value": 2}, {"site": "Tap 3", "parameter": "pH", "value": 7.2}]
    )
    assert q[0]["boil_water"] and q[1]["ok"]


def test_customers_tankers_repairs_notices():
    hit = N.affected_customers(CUST, ["J5", "J6"])
    assert hit[0]["id"] == "H-1" and hit[1]["id"] == "CH-1"
    plan = N.tanker_plan(hit, 12)
    assert plan["litres"] == 20000 + 1500 + 2250 + 6000 + 3750 and plan["tanker_trips"] == 4
    jobs = N.repair_order(
        [
            {"id": "A", "people_affected": 100, "hours_to_fix": 2},
            {"id": "B", "people_affected": 50, "critical_sites": 1, "hours_to_fix": 4},
        ]
    )
    assert jobs[0]["id"] == "B"
    assert "Draft" in N.notice("Ward 4", datetime(2026, 12, 20, 2), None)
    assert "ubaal" in N.boil_notice("Ward 4", "E. coli found", "ur")


def test_nrw_hours_svg_reports(tmp_path):
    n = N.nrw(10000, 7000, 200, 300)
    assert n["non_revenue_pct"] == 30.0 and n["real_losses_m3"] == 2500
    h = N.hours_without(
        [
            {"area": "A", "start": "2026-12-20T00:00", "end": "2026-12-20T05:00"},
            {"area": "A", "start": "2026-12-20T04:00", "end": "2026-12-20T06:00"},
            {"area": "B", "start": "2026-12-20T00:00", "end": "2026-12-21T02:00"},
        ]
    )
    assert h == {"B": 26.0, "A": 6.0}
    assert N.RED in N.hours_chart_svg(h) and N.RED in N.map_svg(NET, ["J5"], ["P5"], ["P4"])
    assert "tanker chakkar" in N.report(NET, ["P4", "V1"], CUST, 12, "ur")
    fails = N.quality([{"site": "Tap 3", "parameter": "turbidity", "value": 6}])
    assert "turbidity 6.0 NTU" in N.regulator_report(
        "Burst", "Ward 4", datetime(2026, 12, 20, 2), None, 900, fails, ["x"]
    )
    assert "What to change" in N.lessons("Burst", ["02:00 burst"])
    out = tmp_path / "o"
    rc = main(
        [
            str(X / "town.inp"),
            "--close",
            "P4,V1",
            "--customers",
            str(X / "customers.csv"),
            "--complaints",
            "J5",
            "--scada",
            str(X / "scada.csv"),
            "--out",
            str(out),
        ]
    )
    assert rc == 0 and json.loads((out / "incident.json").read_text())["cut_off"] == ["J4", "J5", "J6"]
