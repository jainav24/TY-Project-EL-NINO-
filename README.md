# AgriRisk AI

> **AI-Driven Risk Assessment Model for Agricultural Insurance Claims under El Niño Weather Anomalies using Survival Analysis**  
> *A B2B / B2G Actuarial Intelligence & Agronomic Early-Warning Platform for Maharashtra (Vidarbha & Marathwada)*

[![CI Gate](https://github.com/placeholder/agririsk/actions/workflows/ci.yml/badge.svg)](https://github.com/placeholder/agririsk/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688.svg)](https://fastapi.tiangolo.com)
[![React 19](https://img.shields.io/badge/React-19.0+-61DAFB.svg)](https://react.dev)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.8+-3178C6.svg)](https://www.typescriptlang.org)
[![Tailwind CSS v4](https://img.shields.io/badge/TailwindCSS-v4.0+-38B2AC.svg)](https://tailwindcss.com)

---

## 1. Problem Statement

Under agricultural insurance schemes such as the **Pradhan Mantri Fasal Bima Yojana (PMFBY)**, agricultural insurers, state agriculture departments, and rural lending banks face severe structural challenges:

1. **Binary Classification & Backward Loss Averages:** Insurers traditionally price premiums and statutory solvency reserves using historical multi-year average loss ratios and binary claim/no-claim classifiers. These models evaluate whether a claim occurs by end of season, but ignore **when** physiological failure happens during the 120–150 day crop cycle.
2. **El Niño as Unmodelled Tail Risk:** Macro-climatic teleconnections such as the **Oceanic Niño Index (ONI)** are treated as stochastic anomalies rather than quantifiable shifts in failure hazards. During El Niño drought years, claims surge and cluster heavily during critical flowering and grain-filling windows.
3. **Liquidity Depletion & Settlement Delays:** Without intra-seasonal failure timing intelligence, insurer liquidity reserves are overwhelmed mid-season, causing capital shortfalls and prolonged claim settlement delays that trap vulnerable smallholders in debt cycles.
4. **Disconnection from Field Action:** Traditional insurance operates as a post-harvest compensation mechanism detached from proactive agronomic extension services.

**The AgriRisk Solution:**  
AgriRisk AI models the continuous time-to-claim failure using **Survival Analysis (Kaplan-Meier & Cox Proportional Hazards)**. By linking sea-surface temperature anomalies (NOAA CPC ONI) and gridded monsoon precipitation deficits (IMD) to failure timing across 12 drought-prone districts of Maharashtra, AgriRisk AI provides early actuarial pricing, dynamic reserve stress-testing, and automated agronomic early warnings 30–60 days before critical stress windows.

---

## 2. System Architecture

The following diagram illustrates data ingestion, survival modeling, the pricing/funding pipeline, and frontend modules:

```mermaid
flowchart TD
    subgraph DataSources["Data Provenance Layer"]
        ONI["NOAA CPC Oceanic Niño Index\n(Observed Monthly SST 1990-2023)"]
        IMD["IMD Gridded Rainfall Deviations\n(Observed June-Sept Antecedent Deficit)"]
        DGP["Synthetic Claim DGP\n(Weibull Process α=1.6, λ=280d)"]
    end

    subgraph SurvivalModel["Actuarial ML Engine (backend/ml/)"]
        FE["Feature Engineering\n(Lagged ONI, Sowing-Date RF, Irrigation)"]
        Cox["Cox Proportional Hazards Model\n(Breslow Baseline Hazard, Ridge α=0.2)"]
        Schoenfeld["Diagnostics: Schoenfeld PH Test\n(Global p = 0.3557)"]
        SurvCurve["Survival Curve Generator\nS(t | x) & 80% Covariance Band"]
        FE --> Cox
        Cox --> Schoenfeld
        Cox --> SurvCurve
    end

    subgraph PricingFunding["Pricing & Amortisation Engine (backend/pricing/)"]
        QuoteCalc["Actuarial Pricing Engine\nEL = P × SI × 60% Severity\nPremium = EL × 1.25 Loading"]
        FundingSplit["Tripartite Funding Engine\nGov: 60-70% | Sponsor: 25-35%\nFarmer: 5% (Capped at ₹200/acre)"]
        Amort["Amortisation Engine\n4% Capped APR Concessionary Schedule"]
        QuoteCalc --> FundingSplit
        FundingSplit --> Amort
    end

    subgraph Database["Persistence & Outcome Simulation"]
        SQLite[("SQLite Immutable Ledger\nQuotes, Policies, Instalments, Outcomes")]
        MonteCarlo["Simulate Season Outcomes\n(Stochastic Weibull DGP Verification)"]
    end

    subgraph FrontendModules["Field-Ledger UI Modules (frontend/src/pages/)"]
        M1["Module 1: Apply & Quote (/apply)\n3-Step Application, Real Formulas, AI Chat"]
        M2["Module 2: Policy Register (/policies)\nDense Sortable Ledger, CSV Export, Drawer"]
        M3["Module 3: Portfolio Analysis (/analysis)\nReserve Stress Testing, 30d Windows, Empty State"]
        M4["Module 4: Farmer Advisory (/advisory)\nPublic Early Warning, Agronomic Guidance"]
    end

    ONI --> FE
    IMD --> FE
    DGP --> FE
    SurvCurve --> QuoteCalc
    Amort --> SQLite
    SQLite --> MonteCarlo
    SQLite --> M2
    SQLite --> M3
    QuoteCalc --> M1
    SurvCurve --> M4
```

---

## 3. The Four Core Modules

AgriRisk AI is organized into four purpose-built interfaces styled with an editorial field-ledger aesthetic:

| Module | Route | Target User | Key Capabilities |
| :--- | :--- | :--- | :--- |
| **Apply & Quote** | `/apply` | Farmer / Village Agent | 3-step decision flow: verified district/crop selection; transparent risk tiering and premium computation with 80% confidence bands; interactive tripartite funding breakdown with concessionary instalment schedule; integrated Gemini explanation assistant. |
| **Policy Register** | `/policies` | Insurer / State Admin | Dense tabular policy ledger with multi-column sorting (`aria-sort`), deep search/filtering, CSV export, slide-over detail drawer, and a batch "Simulate Season Outcomes" engine that transparently compares empirical stochastic draws against quoted actuarial expectations. |
| **Portfolio Analysis & Scenario Lab** | `/analysis`, `/analysis/scenarios` | Underwriter / Actuary | Dynamic switching between Benchmark Cohort and Live Register; stress-testing reserves under Neutral ($\Delta\text{ONI} = 0.0$), Moderate ($\Delta\text{ONI} = +0.8$), and Strong ($\Delta\text{ONI} = +1.5$) El Niño regimes; 30-day temporal liquidity windows; shortfall quantification against naive 7.5% flat reserves. |
| **Farmer Advisory** | `/advisory` | Smallholder Farmer (Public) | Free, no-login public early-warning portal; district-crop deep links; 30–60 day advance agronomic guidance (soil moisture preservation, protective irrigation scheduling, drought contingency varieties). |

---

## 4. Actuarial Pricing & Funding Formulas

### Mathematical Formulation

1. **Claim Probability:** Evaluated from the fitted Cox-PH cumulative baseline hazard $\Lambda_0(t)$ at crop season duration $T_{\text{season}}$:
   $$P = 1 - S(T_{\text{season}} \mid x) = 1 - \exp\left(-\Lambda_0(T_{\text{season}}) \cdot \exp(\beta^\top x)\right)$$
2. **Expected Loss (Pure Premium):**
   $$\text{Expected Loss (INR)} = P \times \text{Sum Insured (INR)} \times \text{Severity}$$
   *where $\text{Severity} = 0.60$ (model assumption).*
3. **Actuarial Commercial Premium:**
   $$\text{Actuarial Premium (INR)} = \text{Expected Loss} \times (1 + \text{Loading})$$
   *where $\text{Loading} = 0.25$ (model assumption covering capital and underwriting expenses).*

### Tripartite Funding Split Algorithm

To guarantee smallholder affordability while protecting public fiscal sustainability:
- **Baseline Allocation:** Government pays 65% (valid range 60%–70%), Agribusiness/CSR Sponsor pays 30% (valid range 25%–35%), Farmer pays nominal 5% remainder.
- **Farmer Affordability Cap Policy Switch (`FARMER_CAP_ENABLED`):** Optional policy switch (default `false`). When `false`, the per-acre cap is not applied at all: selected scheme shares are used as chosen and the farmer pays the remainder.
- **Cap-Binding Separation Rule:** When `FARMER_CAP_ENABLED = true` and the nominal farmer share exceeds $\text{Area} \times \text{INR 200}$, the farmer share is clamped to the cap, the scheme's own percentage is strictly preserved, and the excess is tracked as a separate contribution: **Government Cap Top-Up** (`government_cap_topup`).
- **Exact Paisa Preservation:** Sponsor, Government, Cap Top-Up, and Farmer shares are computed with Decimal arithmetic, ensuring $\sum \text{Parts} \equiv \text{Premium}$ down to the exact paisa.

### Worked Numerical Example

**Scenario:** 5.0 acres of Soybean in Jalna during a Moderate El Niño year ($\text{Sum Insured} = \text{INR 30,000 / acre}$, Total $\text{SI} = \text{INR 150,000}$).
- **Fitted Claim Probability ($P$):** $0.1556$ (80% confidence band: $[0.1340, 0.1780]$)
- **Expected Loss:**
  $$\text{EL} = 0.1556 \times \text{INR } 150,000 \times 0.60 = \text{INR } 14,004.00$$
- **Actuarial Premium:**
  $$\text{Premium} = \text{INR } 14,004.00 \times (1 + 0.25) = \text{INR } 17,505.00$$
- **Nominal Shares (65% / 30% / 5%):**
  - Sponsor (30%): $\text{INR } 5,251.50$
  - Nominal Farmer (5%): $\text{INR } 875.25$
  - Farmer Cap ($5.0\text{ acres} \times \text{INR } 200$): $\text{INR } 1,000.00$
  - *Result:* Farmer cap does not bind ($\text{INR } 875.25 < \text{INR } 1,000.00$).
  - Farmer pays: $\text{INR } 875.25$ ($5.00\%$)
  - Sponsor pays: $\text{INR } 5,251.50$ ($30.00\%$)
  - Government pays: $\text{INR } 11,378.25$ ($65.00\%$)
  - $\text{Total} = 11,378.25 + 5,251.50 + 875.25 = \text{INR } 17,505.00$ (exact).

*(If the premium had been INR 25,000, nominal farmer 5% would be INR 1,250. When `FARMER_CAP_ENABLED=true`, capped at INR 1,000, the INR 250 excess is recorded as a separate Government Cap Top-Up, resulting in Govt = INR 16,250 [65.00%], Sponsor = INR 7,500 [30.00%], Cap Top-Up = INR 250 [1.00%], Farmer = INR 1,000 [4.00%], summing to INR 25,000).*

---

## 5. Model Training & Validation Results

*All figures below are transcribed directly and verifiably from `data/processed/metrics.json`.*

### Dataset & Event Characteristics
- **Total Historical Records:** 2,584
- **Total Failure Events:** 325 (Overall event rate: **12.58%**)
- **Censoring Rate:** **87.42%** (right-censored at harvest maturity)
- **Median Follow-up Duration:** 115 days
- **Regularization:** L2 Ridge penalty $\alpha = 0.2$ (selected via 5-fold cross-validation; mean C-index: 0.6590, std: 0.0357)
- **Full Model Fit:** Train Concordance Index = **0.6755** (Log-Likelihood: -2416.64)

### Out-of-Sample Generalization Splits
- **Temporal Holdout (Train 1990–2014, Test 2015–2023):**
  - Train: $n = 1,900$ | Test: $n = 684$ ($95$ test failure events)
  - **Train C-Index:** **0.6890** | **Test C-Index:** **0.6425**
- **Spatial Holdout (Train 8 North/Central Districts, Test 4 South Marathwada Districts):**
  - Test Districts: Beed, Nanded, Parbhani, Latur
  - Train: $n = 1,666$ | Test: $n = 918$ ($94$ test failure events)
  - **Train C-Index:** **0.6581** | **Test C-Index:** **0.5881**

### Proportional Hazards Assumption (Schoenfeld Test)
- **Global Test Statistic:** $p = \mathbf{0.3557}$ (Assumption satisfied; $p > 0.05$)
- `lagged_oni`: test statistic $0.8530$, $p = 0.3557$
- `antecedent_rf_dev`: test statistic $0.4090$, $p = 0.5225$
- `irrigated_fraction`: test statistic $0.3353$, $p = 0.5626$

### Key Rating Covariates & Hazard Ratios

| Covariate | Unit / Scale | Coefficient ($\beta$) | Std Error | Hazard Ratio ($\text{e}^\beta$) | 95% Confidence Interval | $p$-value |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `lagged_oni` | Per $+1.0^\circ\text{C}$ SST anomaly | $+0.1859$ | $0.0487$ | **1.2043** | $[1.0947, \, 1.3249]$ | $0.00013$ |
| `antecedent_rf_dev` | Per $+1\%$ monsoon rainfall departure | $-0.0068$ | $0.0016$ | **0.9932** | $[0.9901, \, 0.9963]$ | $2.09 \times 10^{-5}$ |
| `irrigated_fraction` | Full irrigation (1.0 vs 0.0) | $-0.1795$ | $0.2264$ | **0.8357** | $[0.5362, \, 1.3025]$ | $0.4280$ |
| `season_rabi` | Rabi season vs Kharif baseline | $-0.0659$ | $0.0777$ | **0.9362** | $[0.8040, \, 1.0902]$ | $0.3961$ |
| `dist_Jalna` | Jalna district fixed effect | $+0.3199$ | $0.1162$ | **1.3770** | $[1.0965, \, 1.7292]$ | $0.0059$ |

### Horizon Calibration Accuracy (Binned Mean Absolute Error)
Evaluated across 4 equal-sized risk quartiles (646 records each) comparing predicted survival against Kaplan-Meier empirical estimates:
- **Day 60 Horizon:** Mean Absolute Error = **0.0154** (1.54%)
- **Day 90 Horizon:** Mean Absolute Error = **0.0261** (2.61%)
- **Day 120 Horizon:** Mean Absolute Error = **0.0289** (2.89%)

---

## 6. Data Provenance & Academic Honesty

In strict adherence to academic honesty and research ethics:

| Dataset Component | Source | Real vs Synthetic | Public Accessibility |
| :--- | :--- | :--- | :--- |
| **Oceanic Niño Index (ONI)** | NOAA Climate Prediction Center (CPC) | **Real Observed Data** | Publicly accessible 3-month running mean ERSST.v5 SST anomalies in the Niño 3.4 region (1990–2023). |
| **Antecedent Monsoon Rainfall** | India Meteorological Department (IMD) | **Real Observed Data** | Historical district-level rainfall departure series (% deviation from long-period average). |
| **Irrigation & Crop Normal Yields** | Maharashtra Directorate of Agriculture / DES | **Real Secondary Statistics** | District net irrigated area proportions and notified sum-insured schedules. |
| **Claim-Level Policies & Timings** | Parametric Weibull DGP ($\alpha=1.6, \lambda=280\text{d}$) | **Synthetic Simulation** | **PMFBY claim-level microdata is proprietary and confidential.** Simulated according to agronomic principles. |

*All synthetic components are tagged with `data_source = "synthetic"` in API responses and clearly marked in the UI.*

---

## 7. How to Run & Verify

### Prerequisites
- Python 3.11+
- Node.js 20+ & npm

### 1. Backend Setup & Test Suite
```bash
# Navigate to agririsk backend
cd agririsk

# Activate virtual environment
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r backend/requirements.txt

# Run linting check (Ruff)
ruff check backend

# Run complete automated test suite (55 tests)
pytest backend/tests -v
```

### 2. Frontend Setup & Build
```bash
cd agririsk/frontend

# Install frontend dependencies
npm ci

# Typecheck and production build
npm run build
```

### 3. Launch Development Servers
```bash
# Terminal 1: FastAPI Server (Port 8000)
cd agririsk
uvicorn backend.main:app --reload --port 8000

# Terminal 2: React Vite Client (Port 5173)
cd agririsk/frontend
npm run dev
```
Open your browser at `http://localhost:5173`.

---

## 8. Limitations & Scope

1. **Area-Level Indexing:** Model predictions apply to district-crop-season cohorts. Micro-topographical variations, individual soil chemistry, and hyper-local farm management practices are not captured.
2. **Synthetic Claim Events:** Because true PMFBY claim records are not publicly disaggregated, claims are generated from a parametric DGP. Model performance demonstrates methodology on realistic synthetic data rather than audited statutory filings.
3. **Severity Assumption:** The 60% loss severity is a static empirical assumption (`DEFAULT_SEVERITY = 0.60`). In reality, loss severity fluctuates dynamically depending on crop phenological stage at failure.
4. **Hypothetical Sponsor Model:** The proposed tripartite co-financing model (25%–35% corporate/CSR sponsorship) is an academic policy proposal, not currently enacted under statutory PMFBY operational guidelines.
5. **Absence of Settlement Delay Microdata:** While settlement delays of 6–12 months are widely documented in parliamentary reports, precise day-level claim disbursal records were unavailable for time-to-settlement duration modeling.
6. **ENSO Multi-Driver Climate System:** ENSO is one of several climatic drivers. Indian monsoon rainfall is also influenced by the Indian Ocean Dipole (IOD), Madden-Julian Oscillation (MJO), and local convective weather systems.
7. **No Regulatory Approval:** AgriRisk AI is a final-year academic prototype and research demonstration. It has not been approved by the Insurance Regulatory and Development Authority of India (IRDAI) for statutory underwriting.
