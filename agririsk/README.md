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
        DGP["Synthetic Claim DGP\n(Weibull Process ρ=1.4, λ=0.00015)"]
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
        FundingSplit["Co-Financing Engine\nOfficial Rules (PMFBY), Linked & Custom Schemes\nFarmer Share Per Selected Scheme"]
        Amort["Amortisation Engine\n4% Capped APR Concessionary Schedule"]
        QuoteCalc --> FundingSplit
        FundingSplit --> Amort
    end

    subgraph Database["Persistence & Outcome Simulation"]
        SQLite[("SQLite Immutable Ledger\nQuotes, Policies, Instalments, Outcomes")]
        MonteCarlo["Simulate Season Outcomes\n(Stochastic Weibull DGP Verification)"]
    end

    subgraph FrontendModules["Field-Ledger UI Modules (frontend/src/pages/)"]
        M1["Module 1: Apply & Quote (/apply)\n5-Step Application, Real Formulas, AI Chat"]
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
| **Apply & Quote** | `/apply` | Farmer / Village Agent | 5-step decision flow: personal details and consent; verified district/crop selection; transparent risk tiering and premium computation with 80% confidence bands; co-financing scheme selection; interactive multi-party funding breakdown with instalment schedule; integrated Help assistant. |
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

### Co-Financing Schemes Catalog & Funding Split Architecture

AgriRisk AI structures co-financing into official rules, linked programmes, reference-only programmes, and custom schemes (`backend/pricing/schemes.yaml`):

| Scheme Kind | Origin | Share Basis | Description & Real-World Role |
| :--- | :--- | :--- | :--- |
| **Official Rules** | `official` | Scheme Guideline Rules | Official government frameworks (e.g. PMFBY guideline rules, Central cap, State residual subvention). |
| **Linked Programmes** | `linked_real` | Model Assumption | Real government initiatives (MISS, PM-KMY, AIF, PM-KISAN, AHIDF, PMFME, Crop Residue Management) or private entities (Tata AIG, Tata Capital, Tata Trusts, Mahindra Finance) that perform real credit, pension, asset financing, insurance, or loan functions. **They do not pay a fixed share of crop-insurance premium; percentages are demonstration assumptions.** |
| **Custom Schemes** | `user_added` | User Configured | User-added government or private schemes registered directly in the interface. |
| **Reference Only** | `reference` | Informational | Contextual agricultural schemes (`R1` Annadata Suraksha Abhiyaan, `R2` Modified Interest Subvention, `R3` PM-KISAN) displayed for farmer awareness; non-selectable for premium co-financing. |

> **Disclaimer:** Linked programmes are real programmes. They do not pay a fixed share of crop-insurance premium. The percentages are assumptions made for this demonstration, and no participation or endorsement by any named organisation is implied.

1. **Official Scheme Rules (`official_rules`):**
   - **PMFBY (Pradhan Mantri Fasal Bima Yojana):** Fully parameterized official rules engine.
     - *Farmer Guideline Rates:* $2.0\%$ for Kharif foodgrains & oilseeds, $1.5\%$ for Rabi foodgrains & oilseeds, $5.0\%$ for commercial/horticultural crops.
     - *Centre Subsidy Cap:* Centre pays $50\%$ of subsidy ($\text{Premium} - \text{Farmer Share}$) capped at a $30\%$ premium rate for un-irrigated holdings ($\text{irrigated\_fraction} < 0.50$) or $25\%$ for irrigated holdings ($\ge 50\%$).
     - *State Residual Absorption:* Any subsidy above the Central cap is absorbed $100\%$ by the State Government.
     - *Private Co-Financing Offset:* When a private scheme is combined with PMFBY, the private contribution offsets the farmer's payable amount up to the guideline share ($\min(\text{private share} \times \text{Premium}, \text{PMFBY farmer share})$). When fully offset, farmer payable drops to ₹0.00 and no instalments are due.
   - **RWBCIS (Restructured Weather Based Crop Insurance Scheme):** Weather-index framework (parameters being verified; bound locked).
   - **State-Borne Farmer Share (Maharashtra):** State ₹1 farmer contribution scheme (parameters being verified; bound locked).
2. **Linked Programmes (`linked_programmes`):**
   - Real government and private programmes with illustrative model-assumed shares (e.g. MISS 70%, PM-KMY 65%, AIF 80%, PM-KISAN 90%, AHIDF 75%, PMFME 85%, Crop Residue 5%; Tata AIG 10%, Tata Capital 15%, Tata Trusts 35%, Mahindra Finance 20%).
   - *Pro-Rata Scaling:* If combined share $S > 98\%$, schemes scale pro-rata to $98\%$, preserving a **configured minimum farmer contribution** of $2.0\%$.
   - *Farmer Affordability Cap:* Farmer out-of-pocket premium is capped at **INR 200.00 per acre**; statutory cap overrides nominal shares and minimum floors, with Government absorbing the residual.
3. **Custom Schemes (`user_added`):**
   - Users may also register custom government or private schemes directly in the interface.
4. **Reference Only (`reference_only`):**
   - Contextual agricultural schemes (`R1` Annadata Suraksha Abhiyaan, `R2` Modified Interest Subvention, `R3` PM-KISAN) displayed for farmer awareness; non-selectable for premium co-financing.
- **Exact Paisa Arithmetic:** All contributions are quantized to ₹0.01 with exact paisa conservation ($\sum \text{Shares} \equiv \text{Premium}$).

### Worked Numerical Examples

**Case 1 (S Below 98%):** Premium INR 10,000 on 10 acres (Cap = INR 2,000). Gov Scheme (50%), Private Scheme (30%).
- Raw total $S = 80\% \le 98\% \implies \text{adjusted} = \text{false}$.
- Government: INR 5,000.00 (50%). Private: INR 3,000.00 (30%). Farmer: INR 2,000.00 (20%). Cap does not bind. Total: INR 10,000.00.

**Case 2 (S Above 100%):** Premium INR 10,000 on 5 acres (Cap = INR 1,000). Gov Scheme (70%), Private Scheme (40%).
- Raw total $S = 110\% > 98\% \implies \text{adjusted} = \text{true}$.
- Farmer pays configured minimum 2.0% = INR 200.00.
- Gov and Private scaled pro-rata to 98%: Private = INR 3,564.00, Government absorbs residual = INR 6,236.00. Total: INR 10,000.00.

**Case 3 (Cap Precedence):** Premium INR 30,000 on 2 acres (Cap = INR 400). Gov Scheme (55%), Private Scheme (25%).
- Initial farmer share (20%): INR 6,000.00 exceeds cap of INR 400.00 ($2 \times 200$).
- Cap strictly wins: Farmer = INR 400.00 (1.333%). Private = INR 7,500.00 (25%). Government absorbs excess = INR 22,100.00 (73.667%). Total: INR 30,000.00.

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
| **Oceanic Niño Index (ONI)** | NOAA Climate Prediction Center (CPC) | **Real Observed Data** | Publicly accessible 3-month running mean ERSST.v5 SST anomalies in the Niño 3.4 region (1990–2023). In February 2026, NOAA transitioned operational monitoring to RONI (Relative ONI); AgriRisk AI utilizes the calibrated legacy ONI series labeled in UI as "ONI (legacy index, NOAA CPC)". |
| **Antecedent Monsoon Rainfall** | India Meteorological Department (IMD) | **Real Observed Data** | Historical district-level rainfall departure series (% deviation from long-period average). |
| **Irrigation & Crop Normal Yields** | Maharashtra Directorate of Agriculture / DES | **Real Secondary Statistics** | District net irrigated area proportions and notified sum-insured schedules. |
| **Claim-Level Policies & Timings** | Parametric Weibull DGP ($\rho=1.4, \lambda=0.00015$) | **Synthetic Simulation** | **PMFBY claim-level microdata is proprietary and confidential.** Simulated according to agronomic principles. |

*All synthetic components are tagged with `data_source = "synthetic"` in API responses and clearly marked in the UI.*

---

## 7. Help Assistant & Safety Governance

AgriRisk AI features a lightweight Help Assistant fixed at the bottom-left of every interface (`POST /api/assistant`), designed to make complex actuarial indices accessible to farmers and field operatives.

### Core Governance Principles
- **Strictly Explanatory & Non-Advisory:** The assistant explains actuarial terms, risk tiers, confidence bands, and funding splits. It **never makes decisions**, **never invents numbers**, and **never offers financial, legal, or agronomic advice** (visible banner: *"Explains the app. Does not give advice."*).
- **Zero Client-Supplied Numbers:** The client only sends `{ message, route, language, quote_id?, policy_id? }`. The backend builds verified context server-side from SQLite records and `metrics.json`.

### Six-Layer Safety Architecture

```mermaid
flowchart TD
    UserQuery["User Help Query"] --> DistressCheck{"1. Deterministic Distress Check\n(Suicide, Self-harm, Debt crisis)"}
    DistressCheck -- "Matched" --> CrisisHelp["Return Emergency Helplines\n(Tele-MANAS 14416, Kisan 1800-180-1551)\nSkip LLM entirely"]
    DistressCheck -- "Clean" --> PIICheck{"2. Pre-Retrieval PII Check\n(Phone, Aadhaar, IFSC)"}
    PIICheck -- "PII Found" --> PIINotice["Drop message & return PII Warning\nNever logged, never echoed"]
    PIICheck -- "Clean" --> RateLimit{"3. In-Memory Rate Limiter\n(10 req/min per IP, 500 calls/day)"}
    RateLimit -- "Exceeded" --> RateLimitErr["HTTP 429 + Retry-After: 60"]
    RateLimit -- "Passed" --> Retrieval["4. YAML Glossary Retrieval\n(help_content.yaml in en, hi, mr)"]
    Retrieval --> ServerCtx["5. Assemble Grounded Context\n(Locked DB Policy/Quote + Model Card)"]
    ServerCtx --> LLMCall["6. Gemini 2.5 Flash Call\n(8s timeout, 1 retry, temperature 0.1)"]
    LLMCall -- "Timeout / 503" --> DeterministicFallback["Deterministic Glossary Fallback\nHTTP 200 (AI unavailable)"]
    LLMCall -- "Success" --> PostChecks{"7. Post-Checks\n- Advice Blocklist ('should buy')\n- Format-Aware Number Grounding"}
    PostChecks -- "Failed Check" --> DeterministicFallback
    PostChecks -- "Passed" --> Deliver["Deliver Grounded Response\nMode: 'ai' with glossary tags"]
```

1. **Pre-Retrieval Deterministic Distress Detection:** Runs before retrieval or LLM execution. Deterministically routes crisis queries to verified official helplines (Tele-MANAS `14416`, Kisan Call Centre `1800-180-1551`, PMFBY Krishi Rakshak `14447`). The model never role-plays counselling.
2. **Pre-Retrieval PII Detection:** Rejects Indian mobile numbers, Aadhaar numbers, and bank IFSC codes before any prompt assembly. False-positive guarded against policy IDs (`Policy 123456789012`) and quote identifiers.
3. **Format-Aware Number Grounding Post-Check:** Extracts all numerical tokens (`1,50,000`, `1.5 lakh`, `15.56%`, `INR 1,50,000`). If a single number is generated that does not exist in the server context or glossary, the entire AI response is discarded and replaced with a deterministic fallback.
4. **Advice Blocklist:** Rejects phrases urging the user to buy, take, or decline coverage in English, Hindi, or Marathi.
5. **Deterministic Offline Fallback:** When Gemini is unreachable or offline, the endpoint returns HTTP 200 with verified definitions from `backend/data/help_content.yaml`.
6. **Rate Limiting & Abuse Prevention:** Enforces 10 requests/minute per IP and a daily API quota of 500 calls.

---

## 8. How to Run & Verify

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

# Run complete automated test suite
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
# Terminal 1: FastAPI Server (Port 8000 on IPv4 loopback)
cd agririsk
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2: React Vite Client (Port 5173)
cd agririsk/frontend
npm run dev
```
Open your browser at `http://localhost:5173`.

> **Troubleshooting Note (IPv4 / IPv6 Loopback):**  
> On modern Windows and macOS systems, Node.js 18+ resolves `localhost` to the IPv6 loopback (`::1`), while Uvicorn defaults to IPv4 (`127.0.0.1`). The Vite development proxy (`frontend/vite.config.ts`) explicitly targets `http://127.0.0.1:8000` to prevent proxy `ECONNREFUSED` connection drops. Always launch Uvicorn with `--host 127.0.0.1` to ensure consistent binding.

---

## 9. Limitations & Scope

1. **Area-Level Indexing:** Model predictions apply to district-crop-season cohorts. Micro-topographical variations, individual soil chemistry, and hyper-local farm management practices are not captured.
2. **Synthetic Claim Events:** Because true PMFBY claim records are not publicly disaggregated, claims are generated from a parametric DGP. Model performance demonstrates methodology on realistic synthetic data rather than audited statutory filings.
3. **Severity Assumption:** The 60% loss severity is a static empirical assumption (`DEFAULT_SEVERITY = 0.60`). In reality, loss severity fluctuates dynamically depending on crop phenological stage at failure.
4. **Hypothetical Sponsor Model:** The proposed tripartite co-financing model (25%–35% corporate/CSR sponsorship) is an academic policy proposal, not currently enacted under statutory PMFBY operational guidelines.
5. **Absence of Settlement Delay Microdata:** While settlement delays of 6–12 months are widely documented in parliamentary reports, precise day-level claim disbursal records were unavailable for time-to-settlement duration modeling.
6. **ENSO Multi-Driver Climate System:** ENSO is one of several climatic drivers. Indian monsoon rainfall is also influenced by the Indian Ocean Dipole (IOD), Madden-Julian Oscillation (MJO), and local convective weather systems.
7. **No Regulatory Approval:** AgriRisk AI is a final-year academic prototype and research demonstration. It has not been approved by the Insurance Regulatory and Development Authority of India (IRDAI) for statutory underwriting.
