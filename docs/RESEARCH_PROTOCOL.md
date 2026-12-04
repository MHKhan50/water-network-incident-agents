# Research protocol — v0.1.0

## Research question
Can a transparent multi-agent workflow produce auditable, resource-constrained incident-response proposals while preserving human control and surfacing evidence uncertainty?

## Agent roles
Intake validates and deduplicates; Risk computes an explainable heuristic score; Evidence labels confidence; Dispatch proposes skill-matched crews; Equity & Safety audits hazards, mismatches, and approval requirements.

## Evaluation plan
Compare the pipeline with (1) severity-only sorting and (2) uncoordinated independent agent proposals. Measure incident coverage, duplicate suppression, crew-skill match rate, unsafe auto-dispatch rate, evidence-hold recall, allocation conflicts, and rationale completeness. Add expert-designed scenarios before making performance claims.

## Limitations
The current version is deterministic and synthetic. Scores are illustrative heuristics, not validated public-health or engineering thresholds. It does not ingest live telemetry, model hydraulic networks, diagnose water quality, or dispatch crews. Every action remains subject to human review.
