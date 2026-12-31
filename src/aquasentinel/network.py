"""Network tools for a water incident: read an EPANET .inp file, estimate pressure at each node, see who loses water
when a valve or pipe is closed, read SCADA/meter files, point to a likely leak from complaints, check water-quality
results, list affected customers with critical ones first, plan tankers, order repairs, draft notices (including a
boil-water notice), map the network, compute non-revenue water and hours without water per area, and write the
report in English or Urdu.

Estimates are for planning and are labelled so. Notices are drafts: the utility and the health authority decide what
is issued. Nothing here operates a valve or pump.
"""

from __future__ import annotations

import csv
import heapq
import io
import math
import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Tuple

BLUE, YELLOW, GREEN, RED = "#1F5AA6", "#F2B705", "#5BAE5B", "#D62828"


@dataclass
class Network:
    junctions: Dict[str, Dict] = field(default_factory=dict)  # id -> elevation, demand
    sources: Dict[str, Dict] = field(default_factory=dict)  # reservoirs and tanks: id -> head
    pipes: Dict[str, Dict] = field(default_factory=dict)  # id -> a, b, length, diameter, roughness, status
    valves: Dict[str, Dict] = field(default_factory=dict)
    coords: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    units: str = "LPS"

    def links(self) -> Dict[str, Dict]:
        return {**self.pipes, **{k: dict(v, length=1.0, roughness=140) for k, v in self.valves.items()}}

    def nodes(self) -> Set[str]:
        return set(self.junctions) | set(self.sources)


def read_inp(text: str) -> Network:
    """The common EPANET sections: JUNCTIONS, RESERVOIRS, TANKS, PIPES, VALVES, COORDINATES, OPTIONS (units)."""
    net, sec = Network(), ""
    for raw in text.splitlines():
        line = raw.split(";")[0].strip()
        if not line:
            continue
        if line.startswith("["):
            sec = line.strip("[]").upper()
            continue
        f = line.split()
        if sec == "JUNCTIONS" and len(f) >= 2:
            net.junctions[f[0]] = {"elev": float(f[1]), "demand": float(f[2]) if len(f) > 2 else 0.0}
        elif sec == "RESERVOIRS" and len(f) >= 2:
            net.sources[f[0]] = {"head": float(f[1]), "kind": "reservoir"}
        elif sec == "TANKS" and len(f) >= 3:
            net.sources[f[0]] = {"head": float(f[1]) + float(f[2]), "kind": "tank"}
        elif sec == "PIPES" and len(f) >= 6:
            net.pipes[f[0]] = {
                "a": f[1],
                "b": f[2],
                "length": float(f[3]),
                "diameter": float(f[4]),
                "roughness": float(f[5]),
                "status": (f[7] if len(f) > 7 else "OPEN").upper(),
            }
        elif sec == "VALVES" and len(f) >= 4:
            net.valves[f[0]] = {
                "a": f[1],
                "b": f[2],
                "diameter": float(f[3]),
                "type": f[4] if len(f) > 4 else "TCV",
                "status": "OPEN",
            }
        elif sec == "COORDINATES" and len(f) >= 3:
            net.coords[f[0]] = (float(f[1]), float(f[2]))
        elif sec == "OPTIONS" and f[0].upper() == "UNITS" and len(f) > 1:
            net.units = f[1].upper()
    return net


def _adj(net: Network, closed: Set[str] = frozenset()) -> Dict[str, List[Tuple[str, str]]]:
    g = defaultdict(list)
    for lid, l in net.links().items():
        if lid in closed or l.get("status") == "CLOSED":
            continue
        g[l["a"]].append((l["b"], lid))
        g[l["b"]].append((l["a"], lid))
    return g


def reachable(net: Network, closed: Set[str] = frozenset()) -> Set[str]:
    g, seen = _adj(net, closed), set(net.sources)
    q = deque(net.sources)
    while q:
        n = q.popleft()
        for m, _ in g[n]:
            if m not in seen:
                seen.add(m)
                q.append(m)
    return seen


def cut_off(net: Network, closed: Set[str]) -> List[str]:
    """Junctions that lose all supply when these pipes or valves are closed."""
    before, after = reachable(net), reachable(net, closed)
    return sorted(n for n in net.junctions if n in before and n not in after)


def pressures(net: Network, closed: Set[str] = frozenset()) -> Dict[str, Optional[float]]:
    """Planning estimate of pressure head (m) per junction: each junction is fed along its least-resistance path
    from a source (a spanning tree), demands add up downstream and Hazen-Williams head loss is taken pipe by pipe.
    Loops are ignored, so real pressures in a looped network are usually a little higher."""
    lps = {
        "LPS": 1.0,
        "LPM": 1 / 60,
        "MLD": 1e6 / 86400,
        "CMH": 1000 / 3600,
        "CMD": 1000 / 86400,
        "GPM": 0.0631,
        "CFS": 28.317,
        "MGD": 43.81,
    }.get(net.units, 1.0)
    links, g = net.links(), _adj(net, closed)
    dist, parent = {s: 0.0 for s in net.sources}, {}
    pq = [(0.0, s) for s in net.sources]
    while pq:
        d, n = heapq.heappop(pq)
        if d > dist.get(n, math.inf):
            continue
        for m, lid in g[n]:
            l = links[lid]
            w = l["length"] / max(l["diameter"], 1) ** 4.87
            if d + w < dist.get(m, math.inf):
                dist[m], parent[m] = d + w, (n, lid)
                heapq.heappush(pq, (d + w, m))
    flow = defaultdict(float)
    for n in sorted(parent, key=lambda k: -dist[k]):
        flow[n] += net.junctions.get(n, {}).get("demand", 0.0) * lps / 1000  # m3/s
        flow[parent[n][0]] += flow[n]
    head = {s: v["head"] for s, v in net.sources.items()}
    for n in sorted(parent, key=lambda k: dist[k]):
        up, lid = parent[n]
        l = links[lid]
        q, c, dm = flow[n], l["roughness"], l["diameter"] / 1000
        hl = 10.67 * l["length"] * q**1.852 / (c**1.852 * dm**4.8704) if q > 0 and dm > 0 else 0.0
        head[n] = head[up] - hl
    return {j: (round(head[j] - v["elev"], 1) if j in head else None) for j, v in net.junctions.items()}


def read_scada(text: str) -> Dict[str, List[Tuple[datetime, float]]]:
    """CSV in long form (timestamp,sensor,value) or wide form (timestamp, one column per sensor)."""
    rows = list(csv.DictReader(io.StringIO(text)))
    out = defaultdict(list)
    if not rows:
        return out
    tcol = next(c for c in rows[0] if c.lower() in ("timestamp", "time", "datetime", "date"))
    long = {"sensor", "value"} <= {c.lower() for c in rows[0]}
    for r in rows:
        t = datetime.fromisoformat(r[tcol].replace("Z", "")[:19])
        if long:
            low = {k.lower(): v for k, v in r.items()}
            if low["value"] not in ("", None):
                out[low["sensor"]].append((t, float(low["value"])))
        else:
            for k, v in r.items():
                if k != tcol and v not in ("", None):
                    out[k].append((t, float(v)))
    return {k: sorted(v) for k, v in out.items()}


def sudden_drops(series: Dict[str, List[Tuple[datetime, float]]], fraction: float = 0.25) -> List[Dict]:
    """A reading falling by more than `fraction` against the previous hour's mean: pressure loss or a burst."""
    out = []
    for s, pts in series.items():
        for i in range(1, len(pts)):
            t, v = pts[i]
            prev = [x for tt, x in pts[:i] if t - tt <= timedelta(hours=1)]
            base = sum(prev) / len(prev) if prev else pts[i - 1][1]
            if base > 0 and (base - v) / base >= fraction:
                out.append({"sensor": s, "time": t, "from": round(base, 2), "to": v})
                break
    return out


def leak_suspects(net: Network, complaints: List[str], top: int = 3) -> List[Dict]:
    """Complaint nodes (low pressure, no water) point upstream: the pipes whose closure would cut off most of the
    complaining nodes and few others are the likeliest places to look first."""
    comp = set(complaints)
    scores = []
    for lid in net.links():
        lost = set(cut_off(net, {lid}))
        if not lost:
            continue
        hit = len(lost & comp)
        if hit:
            precision, recall = hit / len(lost), hit / len(comp)
            scores.append(
                {
                    "link": lid,
                    "explains": hit,
                    "of": len(comp),
                    "also_affects": len(lost - comp),
                    "score": round(2 * precision * recall / (precision + recall), 3),
                }
            )
    return sorted(scores, key=lambda x: (-x["score"], x["also_affects"]))[:top]


LIMITS = {  # simplified from WHO guidelines and the UK drinking-water regulations; check your local standard
    "e_coli": (None, 0, "count/100 ml"),
    "coliforms": (None, 0, "count/100 ml"),
    "chlorine_free": (0.2, 5.0, "mg/l"),
    "turbidity": (None, 4.0, "NTU"),
    "ph": (6.5, 9.5, ""),
    "nitrate": (None, 50.0, "mg/l"),
    "lead": (None, 0.01, "mg/l"),
    "arsenic": (None, 0.01, "mg/l"),
}


def quality(results: List[Dict]) -> List[Dict]:
    """results: site, parameter, value. Fails list the limit; microbiological fails suggest a boil-water notice."""
    out = []
    for r in results:
        p = re.sub(r"[^a-z]+", "_", r["parameter"].lower()).strip("_")
        if p not in LIMITS:
            continue
        lo, hi, unit = LIMITS[p]
        v = float(r["value"])
        bad = (lo is not None and v < lo) or (hi is not None and v > hi)
        out.append(
            {
                "site": r["site"],
                "parameter": p,
                "value": v,
                "unit": unit,
                "ok": not bad,
                "limit": f"{'>= ' + str(lo) if lo is not None else ''}{' and ' if lo is not None and hi is not None else ''}{'<= ' + str(hi) if hi is not None else ''}",
                "boil_water": bad and p in ("e_coli", "coliforms"),
            }
        )
    return out


def affected_customers(customers: List[Dict], nodes: List[str]) -> List[Dict]:
    """customers: id, node, type (hospital, dialysis, care_home, school, home...), people. Critical first."""
    rank = {"hospital": 0, "dialysis": 0, "care_home": 1, "clinic": 1, "school": 2, "business": 3, "home": 3}
    hit = [dict(c, priority=rank.get(c.get("type", "home"), 3)) for c in customers if c["node"] in set(nodes)]
    return sorted(hit, key=lambda c: (c["priority"], -int(c.get("people", 1) or 1)))


def tanker_plan(
    customers: List[Dict],
    hours: float,
    tanker_litres: int = 10000,
    litres_per_person_day: float = 15,
    critical_litres_day: Optional[Dict[str, float]] = None,
) -> Dict:
    """Water needed while supply is off: 15 l/person/day (Sphere minimum) for homes, more for critical sites."""
    crit = critical_litres_day or {"hospital": 40000, "dialysis": 20000, "care_home": 3000}
    days = hours / 24
    stops = []
    for c in customers:
        need = crit.get(c.get("type"), int(c.get("people", 1) or 1) * litres_per_person_day) * days
        stops.append({"id": c["id"], "type": c.get("type", "home"), "litres": round(need)})
    total = sum(s["litres"] for s in stops)
    return {
        "hours": hours,
        "litres": total,
        "tanker_trips": math.ceil(total / tanker_litres) if total else 0,
        "first": [s for s in stops if s["type"] in crit] or stops[:5],
        "stops": stops,
    }


def repair_order(jobs: List[Dict]) -> List[Dict]:
    """jobs: id, people_affected, critical_sites, hours_to_fix, water_lost_m3_per_h. Most benefit per hour first."""
    for j in jobs:
        benefit = j.get("people_affected", 0) + 500 * j.get("critical_sites", 0) + 10 * j.get("water_lost_m3_per_h", 0)
        j["benefit_per_hour"] = round(benefit / max(j.get("hours_to_fix", 1), 0.5), 1)
    return sorted(jobs, key=lambda j: -j["benefit_per_hour"])


def notice(area: str, start: datetime, restore: Optional[datetime], lang: str = "en", tankers: str = "") -> str:
    if lang == "ur":
        s = f"{area} ke sarifeen: {start:%d %B %H:%M} se paani ki supply band hai."
        s += (
            f" Andaza hai ke {restore:%d %B %H:%M} tak bahaal ho jaye gi."
            if restore
            else " Bahaali ka waqt jald bataya jaye ga."
        )
        s += f" Tanker: {tankers}." if tankers else ""
        return s + " Supply wapas aane par pehle chand minute nalka chalayein."
    s = f"Customers in {area}: the water supply has been off since {start:%d %B %H:%M}."
    s += f" We expect to restore it by {restore:%d %B %H:%M}." if restore else " We will share a restore time soon."
    s += f" Bottled water or tanker points: {tankers}." if tankers else ""
    return s + " When supply returns, run the cold kitchen tap for a few minutes. (Draft for the utility to issue.)"


def boil_notice(area: str, reason: str, lang: str = "en") -> str:
    if lang == "ur":
        return (
            f"{area}: paani ubaal kar piyen. Wajah: {reason}. Peene, khana pakane, daant saaf karne aur bachon "
            "ke doodh ke liye paani ko achhi tarah ubaal kar thanda karein. Nahane ke liye theek hai, magar bachon "
            "ka khayal rakhein. Yeh draft hai; sehat ke idaare ki manzoori se jaari hoga."
        )
    return (
        f"BOIL WATER NOTICE (draft) — {area}. Reason: {reason}. Bring tap water to a rolling boil and let it cool "
        "before drinking, cooking, brushing teeth or making baby feeds. It is safe for washing and bathing; take "
        "care with young children. Issue only with the health authority's agreement."
    )


def nrw(
    system_input_m3: float, billed_m3: float, unbilled_authorised_m3: float = 0.0, apparent_losses_m3: float = 0.0
) -> Dict:
    """Non-revenue water in the IWA water-balance sense."""
    nr = system_input_m3 - billed_m3
    real = nr - unbilled_authorised_m3 - apparent_losses_m3
    return {
        "non_revenue_m3": round(nr, 1),
        "non_revenue_pct": round(100 * nr / system_input_m3, 1),
        "real_losses_m3": round(real, 1),
        "real_losses_pct": round(100 * real / system_input_m3, 1),
    }


def hours_without(outages: List[Dict]) -> Dict[str, float]:
    """outages: area, start, end (ISO). Overlaps in one area are counted once."""
    by = defaultdict(list)
    for o in outages:
        by[o["area"]].append((datetime.fromisoformat(o["start"]), datetime.fromisoformat(o["end"])))
    out = {}
    for a, iv in by.items():
        iv.sort()
        total, cur_s, cur_e = 0.0, *iv[0]
        for s, e in iv[1:]:
            if s <= cur_e:
                cur_e = max(cur_e, e)
            else:
                total += (cur_e - cur_s).total_seconds()
                cur_s, cur_e = s, e
        out[a] = round((total + (cur_e - cur_s).total_seconds()) / 3600, 1)
    return dict(sorted(out.items(), key=lambda x: -x[1]))


def map_svg(net: Network, cut: List[str] = (), suspects: List[str] = (), closed: List[str] = ()) -> str:
    """Network map: sources blue, cut-off junctions red, suspected pipes yellow, closed links green dashed."""
    if not net.coords:
        return (
            "<svg xmlns='http://www.w3.org/2000/svg' width='300' height='40'><text y='20'>No coordinates</text></svg>"
        )
    xs, ys = [c[0] for c in net.coords.values()], [c[1] for c in net.coords.values()]
    sx = 560 / ((max(xs) - min(xs)) or 1)
    sy = 400 / ((max(ys) - min(ys)) or 1)

    def P(n):
        x, y = net.coords.get(n, (min(xs), min(ys)))
        return 20 + (x - min(xs)) * sx, 420 - (y - min(ys)) * sy

    parts = [
        "<svg xmlns='http://www.w3.org/2000/svg' width='600' height='440' font-family='sans-serif' font-size='10'>"
    ]
    for lid, l in net.links().items():
        (x1, y1), (x2, y2) = P(l["a"]), P(l["b"])
        col, extra = ("#999", "")
        if lid in suspects:
            col, extra = YELLOW, " stroke-width='5'"
        if lid in closed:
            col, extra = GREEN, " stroke-dasharray='6 4' stroke-width='4'"
        parts.append(
            f"<line x1='{x1:.0f}' y1='{y1:.0f}' x2='{x2:.0f}' y2='{y2:.0f}' stroke='{col}'{extra or ' stroke-width=2'}/>"
        )
    for n in net.nodes():
        x, y = P(n)
        col = BLUE if n in net.sources else RED if n in cut else "#555"
        parts.append(
            f"<circle cx='{x:.0f}' cy='{y:.0f}' r='{7 if n in net.sources else 4}' fill='{col}'/>"
            f"<text x='{x + 6:.0f}' y='{y - 6:.0f}'>{n}</text>"
        )
    return "\n".join(parts + ["</svg>"])


def hours_chart_svg(hours: Dict[str, float]) -> str:
    top = max(hours.values(), default=1) or 1
    parts = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='460' height='{30 + 30 * len(hours)}' font-family='sans-serif' font-size='12'>"
    ]
    for i, (a, h) in enumerate(hours.items()):
        col = RED if h >= 24 else YELLOW if h >= 8 else GREEN
        parts.append(
            f"<text x='0' y='{24 + i * 30}'>{a[:14]}</text><rect x='110' y='{10 + i * 30}' "
            f"width='{300 * h / top:.0f}' height='20' fill='{col}'/><text x='{116 + 300 * h / top:.0f}' y='{24 + i * 30}'>{h} h</text>"
        )
    return "\n".join(parts + ["</svg>"])


def report(net: Network, closed: List[str], customers: List[Dict], hours: float, lang: str = "en") -> str:
    cut = cut_off(net, set(closed))
    hit = affected_customers(customers, cut)
    plan = tanker_plan(hit, hours)
    crit = [c for c in hit if c["priority"] <= 1]
    people = sum(int(c.get("people", 1) or 1) for c in hit)
    if lang == "ur":
        lines = [
            f"# Paani ka waqia: {', '.join(closed)} band",
            "",
            f"- {len(cut)} junctions bina paani ke; takreeban {people} log, {len(crit)} zaroori idaare.",
            f"- {hours:g} ghante ke liye {plan['litres']:,} litre paani chahiye: {plan['tanker_trips']} tanker chakkar.",
            "- Pehle: " + ", ".join(f"{c['id']} ({c['type']})" for c in crit[:5])
            if crit
            else "- Koi zaroori idara mutasir nahi.",
            "",
            "Yeh andaza hai; valve ya pump chalana insaan ka faisla hai.",
        ]
    else:
        lines = [
            f"# Water incident: {', '.join(closed)} closed",
            "",
            f"- {len(cut)} junctions without supply; about {people} people and {len(crit)} critical sites.",
            f"- For {hours:g} hours: {plan['litres']:,} litres needed, {plan['tanker_trips']} tanker trips.",
            "- First: " + ", ".join(f"{c['id']} ({c['type']})" for c in crit[:5])
            if crit
            else "- No critical site affected.",
            "",
            "Planning estimate; operating valves and pumps is a person's decision.",
        ]
    return "\n".join(lines) + "\n"


def lessons(incident: str, timeline: List[str]) -> str:
    return "\n".join(
        [
            f"# After the incident: {incident}",
            "",
            "## What happened",
            *[f"- {t}" for t in timeline],
            "",
            "## What worked",
            "- ",
            "",
            "## What to change",
            "- ",
            "",
            "## Actions (owner, date)",
            "- ",
        ]
    )


def regulator_report(
    incident: str,
    area: str,
    start: datetime,
    end: Optional[datetime],
    people: int,
    quality_fails: List[Dict],
    actions: List[str],
) -> str:
    """Event report in the usual shape (what, where, when, who was affected, water quality, actions). A draft."""
    dur = f"{(end - start).total_seconds() / 3600:.1f} hours" if end else "ongoing"
    q = (
        "; ".join(
            f"{f['site']} {f['parameter']} {f['value']} {f['unit']} (limit {f['limit']})"
            for f in quality_fails
            if not f["ok"]
        )
        or "no failures recorded"
    )
    return "\n".join(
        [
            f"# Event report (draft): {incident}",
            "",
            f"Area: {area}",
            f"Start: {start:%d %B %Y %H:%M}",
            f"Duration: {dur}",
            f"Consumers affected: {people}",
            f"Water quality: {q}",
            "",
            "Actions:",
            *[f"- {a}" for a in actions],
            "",
            "Prepared for the utility's compliance team to check and submit.",
        ]
    )
