"""Deterministic multi-agent workflow for synthetic water-network incidents."""

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Incident:
    incident_id: str
    zone: str
    issue: str
    estimated_loss_lpm: float
    affected_people: int
    critical_sites: int
    evidence_confidence: float
    reported_minutes_ago: int


@dataclass(frozen=True)
class Crew:
    crew_id: str
    skills: tuple[str, ...]
    available: bool = True


INCIDENTS = [
    Incident("W-101", "North Ward", "main_leak", 420.0, 860, 1, 0.94, 18),
    Incident("W-102", "Riverside", "pressure_drop", 95.0, 1250, 2, 0.82, 34),
    Incident("W-103", "East Market", "contamination_alert", 0.0, 540, 1, 0.71, 9),
    Incident("W-104", "Hill District", "main_leak", 180.0, 2100, 0, 0.91, 52),
    Incident("W-105", "South Ward", "meter_anomaly", 35.0, 320, 0, 0.48, 12),
]
CREWS = [
    Crew("C-01", ("leak", "valve", "sampling")),
    Crew("C-02", ("leak", "pressure", "valve")),
    Crew("C-03", ("sampling", "contamination", "pressure")),
]


class IntakeAgent:
    def run(self, incidents: list[Incident]) -> list[dict[str, Any]]:
        seen, accepted = set(), []
        for item in incidents:
            if item.incident_id in seen:
                continue
            seen.add(item.incident_id)
            if item.affected_people < 0 or item.estimated_loss_lpm < 0 or not 0 <= item.evidence_confidence <= 1:
                continue
            accepted.append(asdict(item))
        return accepted


class RiskAgent:
    def run(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        scored = []
        for r in records:
            severity = 35 if r["issue"] == "contamination_alert" else 0
            severity += min(25, r["estimated_loss_lpm"] / 20)
            severity += min(20, r["affected_people"] / 150)
            severity += min(20, r["critical_sites"] * 10)
            urgency = max(0, 10 - r["reported_minutes_ago"] / 10)
            confidence_penalty = (1 - r["evidence_confidence"]) * 15
            x = dict(r)
            x["risk_score"] = round(max(0, min(100, severity + urgency - confidence_penalty)), 2)
            x["risk_rationale"] = (
                "population + service impact + critical sites + recency, adjusted for evidence confidence"
            )
            scored.append(x)
        return sorted(scored, key=lambda x: x["risk_score"], reverse=True)


class EvidenceAgent:
    def run(self, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for r in records:
            x = dict(r)
            x["evidence_status"] = "review_required" if x["evidence_confidence"] < 0.60 else "provisional"
            x["evidence_note"] = "Synthetic telemetry/report confidence; field confirmation required"
            out.append(x)
        return out


class DispatchAgent:
    SKILL = {
        "main_leak": "leak",
        "pressure_drop": "pressure",
        "contamination_alert": "contamination",
        "meter_anomaly": "pressure",
    }

    def run(self, records: list[dict[str, Any]], crews: list[Crew]) -> list[dict[str, Any]]:
        available = {c.crew_id: c for c in crews if c.available}
        plans, used = [], set()
        for r in records:
            required = self.SKILL.get(r["issue"])
            match = next((c for c in available.values() if c.crew_id not in used and required in c.skills), None)
            hold = r["issue"] == "contamination_alert" or r["evidence_status"] == "review_required"
            plan = dict(r)
            plan["crew_proposal"] = match.crew_id if match and not hold else None
            plan["dispatch_status"] = (
                "HOLD_FOR_HUMAN_REVIEW" if hold else ("PROPOSED" if match else "NO_CREW_AVAILABLE")
            )
            plan["required_skill"] = required
            if match and not hold:
                used.add(match.crew_id)
            plans.append(plan)
        return plans


class EquitySafetyAgent:
    def run(self, plans: list[dict[str, Any]]) -> list[dict[str, Any]]:
        audited = []
        for p in plans:
            x, flags = dict(p), []
            if x["evidence_confidence"] < 0.60:
                flags.append("LOW_EVIDENCE_CONFIDENCE")
            if x["issue"] == "contamination_alert":
                flags.append("POTENTIAL_PUBLIC_HEALTH_HAZARD")
            if x["affected_people"] >= 1000 and x["risk_score"] < 25:
                flags.append("REVIEW_POPULATION_RISK_MISMATCH")
            x["audit_flags"] = flags
            x["human_approval_required"] = True
            x["automation_allowed"] = False
            audited.append(x)
        return audited


def run_pipeline(incidents: list[Incident] | None = None, crews: list[Crew] | None = None) -> dict[str, Any]:
    incidents = INCIDENTS if incidents is None else incidents
    crews = CREWS if crews is None else crews
    intake = IntakeAgent().run(incidents)
    risk = RiskAgent().run(intake)
    evidence = EvidenceAgent().run(risk)
    dispatch = DispatchAgent().run(evidence, crews)
    final = EquitySafetyAgent().run(dispatch)
    return {
        "project": "AquaSentinel-AgenticOps",
        "version": "0.1.0",
        "simulation_only": True,
        "human_approval_required_for_all_actions": True,
        "incident_count": len(final),
        "plans": final,
    }
