# AquaSentinel: Water-Network Incident Agents

Version `0.1.0`

**A multi-agent decision-support simulator for equitable urban water-network incident response.**

AquaSentinel explores how agentic systems can help utilities triage synthetic reports of leaks, pressure loss, contamination alerts, and sensor anomalies. It is a research prototype, not an operational utility system.

## What it does
- Validates incident records and suppresses duplicate IDs without deleting source data.
- Scores urgency using a transparent heuristic over loss, population impact, critical sites, recency, and evidence confidence.
- Marks uncertain reports for review.
- Proposes skill-matched crews while preventing automatic dispatch for contamination alerts or low-confidence reports.
- Runs equity and safety checks and requires human approval for every action.
- Exports a machine-readable benchmark report.

## Six-agent workflow
1. Intake & Deduplication Agent
2. Risk Prioritisation Agent
3. Evidence Confidence Agent
4. Crew Dispatch Planning Agent
5. Equity & Safety Audit Agent
6. Human Review Gate (mandatory final control)

## Quick start (macOS / Python 3.11)
```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e ".[dev]"
pytest -q
```

## Run
```bash
aquasentinel demo
aquasentinel benchmark --output reports/benchmark.json
```

## Real-data study: leak detection on BattLeDIM (in progress)

`leak_study/battledim_study.py` tests leak detectors on the real SCADA data of the L-Town benchmark (BattLeDIM 2020;
Vrachimis et al.; Zenodo 4017659, CC BY 4.0; downloaded at run time, not redistributed). Each day is summarised by
its 02:00-05:00 night flows and pressures. Detectors: night inflow, a ridge model of night pressures, and the two
combined. Baselines: fitted once on December 2018 (frozen), or refitted every week on the last 14, 28 or 56 days
without labels. A 2019 leak counts as found if an alarm (2 days above the baseline's 99th percentile) fires within
30 days of its start. Kaggle CPU notebook: `notebooks/battledim_leak_cpu.ipynb`. Results will be added here.

## Research direction
Study multi-agent coordination under scarce crew capacity, evidence uncertainty, public-health hazards, and equity constraints. The protocol in `docs/RESEARCH_PROTOCOL.md` defines baseline comparisons and evaluation metrics.

## Safety and scope
All data are fictional. No real locations, people, water-quality readings, or utility systems are represented. Scores are illustrative, not validated thresholds. Do not use this software to make real-world drinking-water, public-health, engineering, or emergency decisions. It has no live integrations and cannot dispatch crews or control infrastructure.

## Repository
Suggested GitHub repository: `aquasentinel-agenticops`

## Status

Version 0.1.0, research prototype. 6 tests pass. Incidents are synthetic; urgency scores are transparent rules, not calibrated predictions.
