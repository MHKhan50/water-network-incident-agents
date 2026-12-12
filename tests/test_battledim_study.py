import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "leak_study"))
import battledim_study as bs  # noqa: E402


def _write(path, df):
    """BattLeDIM style: ';' separator and decimal comma."""
    out = df.copy()
    out.insert(0, "Timestamp", out.index.strftime("%Y-%m-%d %H:%M"))
    out.to_csv(path, sep=";", decimal=",", index=False)


def _fake(tmp, leak_day="2019-04-10", leak=6.0):
    rng = np.random.default_rng(0)
    t = pd.date_range("2018-01-01", "2019-12-31 23:55", freq="60min")
    hour = t.hour.to_numpy()
    demand = 50 + 30 * np.sin((hour - 6) / 24 * 2 * np.pi)
    flow_leak = np.where(t >= pd.Timestamp(leak_day), leak, 0.0)
    F = pd.DataFrame({"PUMP_1": 0.4 * demand, "p227": 0.6 * demand + flow_leak,
                      "p235": 5 + rng.normal(0, 0.2, len(t))}, index=t)
    P = pd.DataFrame({f"n{i}": 60 - 0.05 * demand - 0.3 * flow_leak * (i % 3 == 0) + rng.normal(0, 0.05, len(t))
                      for i in range(9)}, index=t)
    L = pd.DataFrame({"p100": flow_leak, "p200": 0.0}, index=t)
    for y in (2018, 2019):
        m = t.year == y
        _write(os.path.join(tmp, f"{y}_SCADA_Pressures.csv"), P[m])
        _write(os.path.join(tmp, f"{y}_SCADA_Flows.csv"), F[m])
        _write(os.path.join(tmp, f"{y}_Leakages.csv"), L[m])


def test_reader_decimal_comma(tmp_path):
    _fake(str(tmp_path))
    df = bs.read_scada(os.path.join(tmp_path, "2018_SCADA_Flows.csv"))
    assert list(df.columns) == ["PUMP_1", "p227", "p235"]
    assert df.dtypes.map(lambda d: d.kind == "f").all()
    assert df.index[0] == pd.Timestamp("2018-01-01")


def test_leak_events():
    t = pd.date_range("2019-01-01", periods=96, freq="h")
    L = pd.DataFrame({"a": np.r_[np.zeros(10), np.full(86, 3.0)],
                      "b": np.linspace(0, 2, 96), "c": np.zeros(96)}, index=t)
    ev = bs.leak_events(L, t[0]).set_index("pipe")
    assert set(ev.index) == {"a", "b"}
    assert ev.loc["a", "kind"] == "abrupt" and not ev.loc["a", "pre_existing"]
    assert ev.loc["b", "kind"] == "incipient"


def test_onsets_persistence():
    r = pd.Series([0.5, 1.2, 0.8, 1.5, 1.6, 1.7, 0.2, 1.1, 1.1], index=pd.date_range("2019-01-01", periods=9))
    assert bs.onsets(r) == [pd.Timestamp("2019-01-05"), pd.Timestamp("2019-01-09")]


def test_end_to_end_detects_abrupt_leak(tmp_path):
    _fake(str(tmp_path))
    P, F, L = bs.load(str(tmp_path))
    res = bs.run(P, F, L, str(tmp_path / "out"))
    assert res["leaks_2019"]["new"] == 1
    for key in ("frozen|mnf", "frozen|combined", "rolling-28|mnf", "rolling-56|combined"):
        r = res["results"][key]
        assert r["detected"] == 1 and r["median_delay_days"] <= 2, key


def test_chance_control_counts():
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "leak_study"))
    import chance_control as cc
    starts = np.array([10, 50])
    k, d = cc.found(np.array([12, 49, 90]), starts, 7)
    assert k == 1 and d == [2]
