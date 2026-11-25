# AgriRisk AI: Project Instructions & Context

## What this is
AI-Driven Risk Assessment Model for Agricultural Insurance Claims under El Niño Weather Anomalies using Survival Analysis. A final-year project, evaluated by a viva. It must be technically defensible, not just good-looking.

## Problem (revised framing)
Not a direct-to-farmer insurance store. It is a B2B/B2G risk-intelligence and actuarial tool for PMFBY-empaneled insurers, state agriculture departments and rural lending banks, plus a free no-login advisory page for farmers.

Under PMFBY the central and state governments subsidise most of the premium; farmers pay a nominal rate (2% Kharif, 1.5% Rabi, 5% commercial/horticultural). The problem: insurers price and reserve using backward-looking multi-year loss averages and binary claim/no-claim classifiers. These ignore WHEN failure occurs in the crop cycle and treat El Niño as an outlier instead of a measurable hazard shift. During El Niño years claims surge, reserves fall short and settlements are delayed, which hurts indebted small farmers.

Solution: model time-to-claim with Kaplan-Meier and Cox Proportional Hazards, using the Oceanic Niño Index (ONI) and district rainfall deviations, then:
1. stress-test a portfolio under Neutral / Moderate / Strong El Niño scenarios,
2. estimate claim timing and a liquidity reserve with uncertainty,
3. give farmers a free plain-language early-warning advisory,
4. use Gemini only to EXPLAIN model outputs in plain language.

## Objectives -> code
1 Survival modelling (KM + Cox-PH)        backend/ml/
2 Leakage-free climate features            backend/ml/feature_engineering.py
3 What-if scenario stress test             backend/api/routes.py  POST /what-if
4 Public farmer advisory                   backend/api/advisory.py, frontend/src/pages/FarmerAdvisory.tsx
5 Gemini explainability                    backend/api/chat.py

## Stack
Backend: Python 3.11+, FastAPI, pydantic v2, pandas, numpy, lifelines, scikit-learn, google-genai.
Frontend: Vite, React, TypeScript, Tailwind v4, Recharts, TanStack Query, react-router.
Tests: pytest. Lint: ruff.

## Non-negotiable honesty rules
- Real PMFBY claim-level data is NOT public. Claims are SIMULATED from a documented data-generating process. ONI and rainfall may be real.
- Anything derived from simulated data carries data_source = "synthetic" in code and API responses, and a visible "Simulated data" label in the UI.
- Never invent a number. If a metric is not computed by code, it does not appear in the UI, README or chat answers.
- Statistics quoted from the problem statement (claim surges of 300-500%, 6-12 month settlement delays, exact subsidy percentages, 30-60 day advance warning) are UNVERIFIED. Keep them out of the UI and put them in docs/claims_to_verify.md with a "source needed" column.
- Dates and units are always shown. Money is in INR lakh/crore.

## Code rules
- No stubs, no TODO placeholders, no dead code. Small modules, type hints.
- Config via environment variables (pydantic-settings), never hardcoded keys.
- Every feature has a test. Run pytest and ruff before declaring a part done.
- Work in the part I name, stop at its end, and summarise what changed.
- Ask before adding a dependency that is not in the stack above.

## Repo layout
backend/{main.py,config.py,data/,ml/,api/,tests/}
frontend/src/{pages,components,lib}
data/{raw,processed} (gitignored)   docs/   README.md
