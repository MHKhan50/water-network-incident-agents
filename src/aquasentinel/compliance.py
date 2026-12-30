"""Drinking-water compliance evidence triage (WaterWatch).

Reads the EPA ECHO SDWA downloads (https://echo.epa.gov/tools/data-downloads, SDWA dataset) for a set of public water
systems and drafts a case file for a regulator or utility reviewer:

* SDWA_PUB_WATER_SYSTEMS.csv            PWSID, PWS_NAME, PWS_TYPE_CODE, POPULATION_SERVED_COUNT, PRIMARY_SOURCE_CODE, ...
* SDWA_VIOLATIONS_ENFORCEMENT.csv       PWSID, VIOLATION_ID, VIOLATION_CODE, VIOLATION_CATEGORY_CODE,
                                        IS_HEALTH_BASED_IND, CONTAMINANT_CODE, NON_COMPL_PER_BEGIN_DATE,
                                        NON_COMPL_PER_END_DATE, VIOLATION_STATUS, RTC_DATE, ENFORCEMENT_ID,
                                        ENFORCEMENT_DATE, ENFORCEMENT_ACTION_TYPE_CODE

The download has one row per violation-enforcement pair; rows are grouped back into violations. Every statement in the
case file is one of three kinds and is labelled so: FACT (a field copied from a record, with its record id), JOIN (two
records linked by id and date) or QUESTION (a gap for a person to check). The case file never says whether water is
safe: a record is not proof of current water quality, and `unsupported()` rejects any draft text that says it is.

Evidence gaps flagged per violation:
    open           status Unaddressed, or Addressed with no return-to-compliance date
    no_action      health-based and no enforcement action at all
    slow_action    first enforcement more than `slow_days` after the violation began
    rtc_mismatch   status Resolved/Archived but no RTC date, or an RTC date before the violation began
    dates          end date before begin date
    unknown_system violation for a PWSID missing from the systems file (entity link failed)
"""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

CONCLUSION = re.compile(
    r"\b(water is (now )?(safe|unsafe|contaminated|clean)|safe to drink|unsafe to drink|"
    r"no risk|poses? (a |no )?(health )?risk|is compliant now|fully compliant)\b",
    re.I,
)


def _date(s: str | None) -> date | None:
    s = (s or "").strip()
    if not s:
        return None
    for fmt in ("%m/%d/%Y", "%Y-%m-%d", "%d-%b-%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


@dataclass
class Violation:
    pwsid: str
    vid: str
    code: str
    category: str
    health: bool
    contaminant: str
    begin: date | None
    end: date | None
    status: str
    rtc: date | None
    actions: list[tuple[str, date | None, str]] = field(default_factory=list)  # (enforcement id, date, type)
    gaps: list[str] = field(default_factory=list)


def load(systems: Path, violations: Path) -> tuple[dict[str, dict], list[Violation]]:
    with open(systems, newline="", encoding="utf-8-sig") as f:
        sysmap = {r["PWSID"].strip(): r for r in csv.DictReader(f)}
    by_id: dict[tuple[str, str], Violation] = {}
    with open(violations, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            key = (r["PWSID"].strip(), r["VIOLATION_ID"].strip())
            v = by_id.get(key)
            if v is None:
                v = by_id[key] = Violation(
                    key[0],
                    key[1],
                    r.get("VIOLATION_CODE", ""),
                    r.get("VIOLATION_CATEGORY_CODE", ""),
                    r.get("IS_HEALTH_BASED_IND", "").strip().upper() == "Y",
                    r.get("CONTAMINANT_CODE", ""),
                    _date(r.get("NON_COMPL_PER_BEGIN_DATE")),
                    _date(r.get("NON_COMPL_PER_END_DATE")),
                    r.get("VIOLATION_STATUS", ""),
                    _date(r.get("RTC_DATE")),
                )
            eid = (r.get("ENFORCEMENT_ID") or "").strip()
            if eid and eid not in {a[0] for a in v.actions}:
                v.actions.append((eid, _date(r.get("ENFORCEMENT_DATE")), r.get("ENFORCEMENT_ACTION_TYPE_CODE", "")))
    return sysmap, list(by_id.values())


def triage(sysmap: dict[str, dict], violations: list[Violation], slow_days: int = 180) -> list[Violation]:
    for v in violations:
        st = v.status.strip().lower()
        if v.pwsid not in sysmap:
            v.gaps.append("unknown_system")
        if st == "unaddressed" or (st == "addressed" and v.rtc is None):
            v.gaps.append("open")
        if v.health and not v.actions:
            v.gaps.append("no_action")
        dated = sorted(d for _, d, _ in v.actions if d)
        if v.begin and dated and (dated[0] - v.begin).days > slow_days:
            v.gaps.append("slow_action")
        if (st in ("resolved", "archived") and v.rtc is None) or (v.rtc and v.begin and v.rtc < v.begin):
            v.gaps.append("rtc_mismatch")
        if v.begin and v.end and v.end < v.begin:
            v.gaps.append("dates")
    return violations


def unsupported(text: str) -> list[str]:
    """Phrases in draft text that state a water-safety or compliance conclusion the records cannot support."""
    return [m.group(0) for m in CONCLUSION.finditer(text)]


def casefile(sysmap: dict[str, dict], violations: list[Violation], pwsid: str) -> str:
    s = sysmap.get(pwsid)
    vs = sorted((v for v in violations if v.pwsid == pwsid), key=lambda v: v.begin or date.min, reverse=True)
    out = [f"# Compliance evidence case file: {pwsid}", ""]
    if s:
        out.append(
            f"- FACT [{pwsid}, systems file] {s.get('PWS_NAME', '').strip()}; type "
            f"{s.get('PWS_TYPE_CODE', '')}; population served {s.get('POPULATION_SERVED_COUNT', '')}; "
            f"primary source {s.get('PRIMARY_SOURCE_CODE', '')}"
        )
    else:
        out.append(f"- QUESTION {pwsid} is not in the systems file: check the PWSID before using these records")
    health = [v for v in vs if v.health]
    out += [
        f"- FACT {len(vs)} violation record(s) in the download, {len(health)} health-based",
        "",
        "## Violations",
        "",
        "| Violation | Code | Contaminant | Health-based | Period | Status | RTC | Actions | Gaps |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for v in vs:
        per = f"{v.begin or '?'} – {v.end or 'open'}"
        acts = "; ".join(f"{t} {d or '?'} ({e})" for e, d, t in v.actions) or "none"
        out.append(
            f"| {v.vid} | {v.code} | {v.contaminant} | {'Y' if v.health else 'N'} | {per} | {v.status} | "
            f"{v.rtc or ''} | {acts} | {', '.join(v.gaps) or ''} |"
        )
    qs = [(v, g) for v in vs for g in v.gaps]
    out += ["", "## Questions for the reviewer", ""]
    text = {
        "open": "no return-to-compliance date: is the violation still open?",
        "no_action": "health-based with no enforcement action on record: was an action taken that is not shown?",
        "slow_action": "first enforcement came late: check the timeline",
        "rtc_mismatch": "status and return-to-compliance date disagree",
        "dates": "the period ends before it begins: data entry error?",
        "unknown_system": "PWSID not found among systems",
    }
    out += [f"- QUESTION [{v.vid}] {text[g]}" for v, g in qs] or ["- none from the records"]
    out += [
        "",
        "These records can be late or incomplete. This file makes no statement about current water quality; "
        "that is for the regulator and the utility to judge from current sampling.",
        "",
    ]
    body = "\n".join(out)
    if unsupported(body):  # a record field itself carried conclusion wording
        raise ValueError(f"case file for {pwsid} contains an unsupported conclusion: {unsupported(body)}")
    return body


def summary(violations: list[Violation]) -> dict:
    gaps = defaultdict(int)
    for v in violations:
        for g in v.gaps:
            gaps[g] += 1
    return {
        "violations": len(violations),
        "health_based": sum(v.health for v in violations),
        "with_gaps": sum(bool(v.gaps) for v in violations),
        "gaps": dict(sorted(gaps.items())),
    }
