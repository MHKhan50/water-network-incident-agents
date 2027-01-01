# AquaSentinel: Water-Network Incident Agents

[![CI](https://github.com/MHKhan50/water-network-incident-agents/actions/workflows/ci.yml/badge.svg)](https://github.com/MHKhan50/water-network-incident-agents/actions/workflows/ci.yml)

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25131881.svg)](https://doi.org/10.5281/zenodo.25131881)

Version `0.1.0`

**A multi-agent decision-support simulator for equitable urban water-network incident response.**

AquaSentinel explores how agentic systems can help utilities triage synthetic reports of leaks, pressure loss, contamination alerts, and sensor anomalies. It is a research prototype, not an operational utility system.

**Main finding (real data):** Headline detection rates mostly measure how often a detector alarms.

## Easy start (no terminal needed)

1. Download this repository (green **Code** button → **Download ZIP**) and unzip it, or clone it.
2. On a Mac, double-click **`start.command`** (the first time, right-click → Open, because it was downloaded).
   On Windows or Linux, run `python -m aquasentinel.ui` after `pip install -e .`.
3. A page opens in your browser. Pick the task, choose your files, press **Run**. The result and every file it
   writes appear on the page, with download links.

The page runs only on your computer and needs the private link printed in the window; nothing is uploaded anywhere.
It is built from the command line, so it always offers exactly what the tool can do.

## Real-data study: leak detection on BattLeDIM

`leak_study/battledim_study.py` tests leak detectors on the real SCADA data of the L-Town benchmark (BattLeDIM 2020;
Vrachimis et al.; Zenodo 4017659, CC BY 4.0; downloaded at run time, not redistributed). Each day is summarised by
its 02:00-05:00 night flows (3 meters) and pressures (33 sensors). Detectors: night inflow, a ridge model of night
pressures, and the two combined. Baselines: fitted once on December 2018 (frozen), or refitted every week on the
last 14, 28 or 56 days without labels. An alarm fires when a day's score exceeds the baseline's 99th percentile for
2 days running. 2019 has 23 leaks: 4 carried over from 2018 and 19 new (9 abrupt, 10 slowly growing).

**Chance control.** A detector that alarms often finds leaks by luck. `leak_study/chance_control.py` moves each
detector's alarm days in time by every possible offset (same number and spacing of alarms) and counts the leaks
found each time. "Chance" below is the mean over those shifts; p is the share of shifts that do at least as well.

| Baseline | Signal | Alarms in 2019 | Found within 7 d | Chance | p | Found within 30 d | Chance |
|---|---|---|---|---|---|---|---|
| frozen | night inflow | 38 | 11 | 11.5 | 0.71 | 18 | 16.7 |
| frozen | night pressures | 8 | 3 | 2.5 | 0.56 | 4 | 4.8 |
| frozen | combined | 10 | 5 | 3.2 | 0.08 | 6 | 5.6 |
| refit, 14 d | night inflow | 10 | 5 | 4.1 | 0.40 | 13 | 11.4 |
| refit, 14 d | night pressures | 24 | 11 | 9.3 | 0.27 | 19 | 18.8 |
| refit, 14 d | combined | 23 | 12 | 8.8 | 0.06 | 19 | 18.2 |
| refit, 28 d | night inflow | 7 | 4 | 2.9 | 0.30 | 10 | 7.9 |
| refit, 28 d | night pressures | 26 | 13 | 9.8 | 0.11 | 19 | 18.1 |
| refit, 28 d | combined | 23 | 12 | 8.5 | 0.05 | 19 | 17.7 |
| refit, 56 d | night inflow | 6 | 3 | 2.4 | 0.47 | 7 | 6.6 |
| refit, 56 d | night pressures | 20 | 10 | 7.8 | 0.17 | 17 | 15.8 |
| refit, 56 d | combined | 15 | 10 | 5.8 | 0.02 | 15 | 14.5 |

![Leaks found against chance](leak_study/results/leak_vs_chance.png)

Findings:

1. **Headline detection rates mostly measure how often a detector alarms.** Counted naively, the refitted pressure
   and combined detectors find all 19 new leaks within 30 days with a median delay of 3 days. Alarms placed at
   random times with the same frequency find 18 of 19.
2. **The frozen night-inflow detector looks best and is no better than chance.** It finds 18 of 19 leaks within 30
   days, but it alarms 38 times in the year, and shifted alarms find 16.7 on average (p = 0.15). It cannot tell a
   new leak from the leaks that are already running.
3. **Within 7 days, refitted combined detectors beat chance a little**: 12 leaks against 8.5 expected (28-day
   refit, p = 0.05) and 10 against 5.8 (56-day refit, p = 0.02). The signal is weak and not stable: across the
   base run and seven sensitivity runs (night window, alarm quantile, persistence), 10 of 96 detector settings
   reach p < 0.05 at 7 days, with no correction for multiple comparisons.
4. **Daily night summaries are likely too coarse for this network.** New leaks peak at 5 to 28 m3/h (median 13),
   and the median leak was still only about 5 m3/h on the day it was flagged. A once-a-day score gives a detector one
   look a day. Stronger competition entries use the full 5-minute data and a hydraulic model of the network; testing
   that is left to future work.

Sensitivity runs are in `leak_study/results/sensitivity/`. Kaggle CPU notebooks: `notebooks/battledim_leak_cpu.ipynb`,
`notebooks/battledim_sensitivity_cpu.ipynb`.

Limits: one network and one year of test data, 19 new leaks; simple statistical detectors only; detection credited
by the date of the alarm, not its location.

## Use it: night-flow check for one meter

```bash
python -m aquasentinel.nightflow meter.csv --price 0.5 --reference-days 20
```

For a small utility, housing society, factory or farm with one logging flow meter (`time,flow` in m3/h). At night
almost nobody uses water, so night flow is mostly leakage. Each night's median flow in the 02:00-05:00 window is
compared with the previous 28 nights (median and MAD); two nights in a row more than 4 MADs above are flagged, with
the excess flow, the water lost per day and its cost. Following the study, a flag is a reason to check, not a leak
found: small leaks inside normal night variation are not claimed, and `--reference-days` reports how many flags the
same rule gives on known-normal nights, its false-alarm rate on that meter.

## Use it: compliance evidence triage (EPA ECHO SDWA records)

`aquasentinel compliance` reads the two SDWA files from the [ECHO data downloads](https://echo.epa.gov/tools/data-downloads)
(public water systems, and violations with enforcement), groups the rows back into violations and flags evidence gaps:
open violations, health-based violations with no enforcement on record, slow first action, status and
return-to-compliance dates that disagree, impossible periods, and violations whose PWSID is not in the systems file.
For each flagged system it writes a case file in which every line is labelled FACT (copied from a record, with its id)
or QUESTION (a gap for a reviewer). The case file never says whether water is safe, and a check rejects draft text
that does: a compliance record is not proof of current water quality.

```bash
aquasentinel compliance --systems examples/compliance/SDWA_PUB_WATER_SYSTEMS.csv \
  --violations examples/compliance/SDWA_VIOLATIONS_ENFORCEMENT.csv --out reports/compliance
```

The example files are synthetic (made-up PWSIDs) in the ECHO column layout; real downloads are not bundled.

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

## Safety and scope
All data are fictional. No real locations, people, water-quality readings, or utility systems are represented. Scores are illustrative, not validated thresholds. Do not use this software to make real-world drinking-water, public-health, engineering, or emergency decisions. It has no live integrations and cannot dispatch crews or control infrastructure.

## Limitations

- **Real-data study:** One network and one year of test data, 19 new leaks; simple statistical detectors only; detection credited by the date of the alarm, not its location.
- **Prototype:** In the prototype, incidents are synthetic; urgency scores are transparent rules, not calibrated predictions.

## Roadmap

Study multi-agent coordination under scarce crew capacity, evidence uncertainty, public-health hazards, and equity constraints. The protocol in `docs/RESEARCH_PROTOCOL.md` defines baseline comparisons and evaluation metrics.

## Development

```bash
make install   # dependencies
make test      # unit tests
make lint      # ruff lint and format check
make run       # aquasentinel --help
make docker    # build the image and run the CLI
```

Every push runs lint and tests on Python 3.10 and 3.12 (GitHub Actions).

## Repository
Suggested GitHub repository: `aquasentinel-agenticops`


## Use it as an MCP server

MCP (Model Context Protocol) is the open standard agents and AI apps use to find and call each other's tools.
`aquasentinel-mcp` (or `python -m aquasentinel.mcp_server`) starts aquasentinel-agenticops as an MCP server over stdio, with no extra packages:
its commands become tools that MUAVİN, other agents, or any MCP client can call. Commands that serve, send, publish
or delete are not offered, so a person still takes those steps. A client configuration looks like:

```json
{"mcpServers": {"aquasentinel": {"command": "aquasentinel-mcp"}}}
```

## Authors

**Muzammal Hussain**

Software engineer, data scientist and AI researcher based in Glasgow, United Kingdom (ORCID: [0009-0001-2570-5686](https://orcid.org/0009-0001-2570-5686)).

## Network tools for an incident

```bash
python -m aquasentinel.network_cli examples/network/town.inp --close P4,V1 \
    --customers examples/network/customers.csv --hours 12 --complaints J5 --scada examples/network/scada.csv --out out
```

- reads EPANET `.inp` files (junctions, reservoirs, tanks, pipes, valves, coordinates)
- a planning estimate of pressure at each junction (Hazen-Williams along the supplying path), before and after a
  closure, and the junctions that lose supply when pipes or valves are closed
- reads SCADA and meter files (long or wide CSV) and flags sudden pressure drops
- points to the pipes most likely to explain a set of no-water or low-pressure complaints
- checks water-quality results against common limits; a microbiological fail suggests a boil-water notice
- affected customers with hospitals, dialysis and care homes first, a tanker plan (15 l/person/day minimum), a
  repair order by benefit per hour
- drafts of the customer notice and boil-water notice (English and Urdu), an event report for the compliance team
  and an after-incident template; issuing them stays with the utility and the health authority
- non-revenue water in the IWA water-balance sense, hours without water per area, a network map and an hours chart
  in the four project colours
