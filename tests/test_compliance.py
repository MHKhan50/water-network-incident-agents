from pathlib import Path

from aquasentinel import compliance as c

EX = Path(__file__).resolve().parents[1] / "examples" / "compliance"


def loaded():
    s, v = c.load(EX / "SDWA_PUB_WATER_SYSTEMS.csv", EX / "SDWA_VIOLATIONS_ENFORCEMENT.csv")
    return s, c.triage(s, v)


def test_rows_group_into_violations_with_their_actions():
    _, vs = loaded()
    assert len(vs) == 6
    v = next(x for x in vs if x.vid == "V1001")
    assert [a[0] for a in v.actions] == ["E501", "E502"] and v.gaps == []


def test_gaps():
    _, vs = loaded()
    g = {v.vid: set(v.gaps) for v in vs}
    assert g["V1002"] == {"rtc_mismatch"}                     # archived with no RTC date
    assert g["V2001"] == {"open", "no_action"}
    assert g["V2002"] == {"open", "slow_action"}
    assert g["V3001"] == {"dates"}
    assert g["V9001"] == {"unknown_system"}


def test_casefile_labels_and_never_concludes_safety():
    s, vs = loaded()
    text = c.casefile(s, vs, "XX0000002")
    assert "FACT [XX0000002" in text and "QUESTION [V2001]" in text
    assert c.unsupported(text) == []
    assert c.unsupported("After the fix the water is safe to drink.") == ["water is safe"]
    assert c.unsupported("The system poses no risk.") == ["poses no risk"]
    assert "QUESTION XX0000009 is not in the systems file" in c.casefile(s, vs, "XX0000009")


def test_summary():
    _, vs = loaded()
    sm = c.summary(vs)
    assert sm["violations"] == 6 and sm["health_based"] == 4 and sm["with_gaps"] == 5
