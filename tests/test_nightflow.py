import random
from datetime import datetime, timedelta

from aquasentinel.nightflow import check, main, night_medians, read, report


def make(tmp_path, leak_day=40, leak=3.0, days=60, seed=0):
    rnd = random.Random(seed)
    p = tmp_path / "m.csv"
    t0 = datetime(2026, 1, 1)
    with open(p, "w") as fh:
        fh.write("time,flow\n")
        for i in range(days * 24 * 4):
            t = t0 + timedelta(minutes=15 * i)
            base = 2.0 if 1 <= t.hour < 6 else 20.0
            extra = leak if (t - t0).days >= leak_day else 0.0
            fh.write(f"{t.isoformat()},{base + extra + rnd.gauss(0, 0.2):.3f}\n")
    return p


def test_finds_a_leak_and_estimates_its_size(tmp_path):
    rows = check(night_medians(read(make(tmp_path))))
    flagged = [r for r in rows if r["flag"]]
    assert flagged and flagged[0]["date"] == "2026-02-11"  # second night of the leak
    assert 2.5 < flagged[0]["excess_m3h"] < 3.5


def test_quiet_meter_gives_no_flags(tmp_path):
    rows = check(night_medians(read(make(tmp_path, leak=0.0))))
    assert not any(r["flag"] for r in rows)


def test_small_leak_inside_normal_variation_is_not_claimed(tmp_path):
    rows = check(night_medians(read(make(tmp_path, leak=0.15))))
    assert not any(r["flag"] for r in rows)


def test_report_costs_and_false_alarm_line(tmp_path):
    rows = check(night_medians(read(make(tmp_path))))
    txt = report(rows, price=0.5, ref_days=20)
    assert "False-alarm check: the same rule flags 0 of the first 20" in txt
    assert "m3/day" in txt and "per day at 0.5/m3" in txt and "not a confirmed leak" in txt


def test_cli(tmp_path, capsys):
    main([str(make(tmp_path)), "--price", "1"])
    assert "flagged" in capsys.readouterr().out
