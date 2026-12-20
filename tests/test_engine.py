from aquasentinel.engine import Incident, IntakeAgent, RiskAgent, run_pipeline


def test_pipeline_returns_all_synthetic_incidents():
    result = run_pipeline()
    assert result["incident_count"] == 5
    assert result["simulation_only"] is True


def test_every_plan_requires_human_approval():
    result = run_pipeline()
    assert all(p["human_approval_required"] for p in result["plans"])
    assert all(not p["automation_allowed"] for p in result["plans"])


def test_contamination_alert_is_held():
    result = run_pipeline()
    alert = next(p for p in result["plans"] if p["issue"] == "contamination_alert")
    assert alert["dispatch_status"] == "HOLD_FOR_HUMAN_REVIEW"
    assert "POTENTIAL_PUBLIC_HEALTH_HAZARD" in alert["audit_flags"]


def test_low_confidence_incident_is_held():
    result = run_pipeline()
    low = next(p for p in result["plans"] if p["incident_id"] == "W-105")
    assert low["dispatch_status"] == "HOLD_FOR_HUMAN_REVIEW"
    assert "LOW_EVIDENCE_CONFIDENCE" in low["audit_flags"]


def test_duplicate_ids_are_deduplicated():
    item = Incident("D-1", "Zone A", "main_leak", 10, 100, 0, 0.9, 2)
    assert len(IntakeAgent().run([item, item])) == 1


def test_risk_score_is_bounded():
    item = Incident("R-1", "Zone B", "main_leak", 99999, 99999, 99, 1, 0)
    score = RiskAgent().run(IntakeAgent().run([item]))[0]["risk_score"]
    assert 0 <= score <= 100
