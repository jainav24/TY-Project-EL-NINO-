# AgriRisk AI: Viva Examination Defense Notes

**Project Title:** AI-Driven Risk Assessment Model for Agricultural Insurance Claims under El Niño Weather Anomalies using Survival Analysis  
**Target Domain:** B2B/B2G Agricultural Insurance Intelligence & Agronomic Early Warning  
**Focus Region:** Vidarbha and Marathwada regions (12 districts), Maharashtra, India  

---

## 1. Two-Minute Spoken Viva Script

*(Speak at a natural, measured pace of ~130–140 words per minute. Total time: ~2 minutes.)*

> "Good morning evaluators. AgriRisk AI is a B2B and B2G actuarial intelligence platform built for agricultural insurers, state agricultural commissioners, and rural credit institutions operating under severe climate anomalies.
>
> In agricultural index schemes like PMFBY, insurers historically price risk using backward-looking multi-year loss ratios and binary classifiers that merely predict whether a claim occurs. This approach has a fundamental flaw: it treats El Niño climatic shocks as random noise rather than quantifiable hazard shifts, and it completely ignores *when* in the 120-to-150 day crop cycle failures take place.
>
> During El Niño drought years, claims surge and cluster heavily during the critical mid-vegetative and flowering windows. When insurers lack temporal failure intelligence, their statutory liquidity reserves are overwhelmed, resulting in delayed claim payouts that exacerbate rural debt.
>
> AgriRisk AI solves this using Survival Analysis. We model time-to-claim failure using a semi-parametric Cox Proportional Hazards framework with a Breslow baseline hazard, regularized via L2 Ridge penalty ($\alpha = 0.2$). Our primary teleconnection driver is the Oceanic Niño Index (lagged ONI) coupled with antecedent monsoon rainfall deviations and district irrigation infrastructure.
>
> Because we model the survival curve $S(t \mid x)$, our engine calculates not only the cumulative seasonal claim probability, but the exact temporal risk distribution across 30-day operational windows.
>
> We deliver this intelligence through four operational modules:
> 1. **Apply & Quote:** An actuarial pricing portal computing risk-based premiums with an 80% confidence band, a co-financing catalog combining official scheme guidelines (e.g. PMFBY) with proposed sponsor schemes, and an amortised 4% concessionary instalment schedule.
> 2. **Policy Register:** An immutable policy ledger featuring Monte Carlo seasonal outcome simulation that transparently audits stochastic draws against quoted actuarial expectations.
> 3. **Data Analysis & Scenario Lab:** An insurer dashboard enabling capital reserve stress-testing across Neutral, Moderate, and Strong El Niño regimes, quantifying liquidity shortfalls against naive baselines.
> 4. **Farmer Advisory:** A free, public, login-free early-warning portal delivering agronomic contingency guidance 30 to 60 days before anticipated stress points.
>
> Crucially, our system never refuses insurance when climate risk is high. Instead, high predictions trigger sound actuarial pricing, higher public/sponsor co-financing, and proactive agronomic advisory to save the crop before it fails."

---

## 2. Answers to the Eight Viva Examination Questions

### Question 1: Why is cover never refused on a high prediction?
**Actuarial & Public Policy Answer:**
Crop insurance operates as a social safety net, not discretionary retail lending or private casualty underwriting. Refusing insurance coverage to vulnerable smallholders in drought-vulnerable agro-ecological zones (such as Marathwada and Vidarbha) creates severe moral hazard, leaves indebted farming families exposed to catastrophic insolvency, and destabilizes rural economies.

In AgriRisk AI, high hazard predictions ($\text{Claim Probability} \ge 25\%$) are handled through three structured mechanisms:
1. **Actuarial Pricing, Not Exclusion:** Premiums are priced to reflect empirical risk rather than suppressed artificially, ensuring insurer solvency.
2. **Social Protection Co-Financing:** The proposed tripartite funding model shifts the incremental cost burden onto government and corporate agribusiness sponsors, capping the farmer's out-of-pocket payment at **INR 200/acre** regardless of risk tier.
3. **Automated Risk Mitigation:** Every high-risk quote automatically attaches a targeted agronomic advisory (specifying supplemental protective irrigation, mulch application, and drought-hardy crop practices) to intervene 30–60 days before physiological failure occurs.

---

### Question 2: Who are the sponsors and would they pay?
**Economic & Legal Answer:**
"Sponsors" in our proposed model refer to two specific institutional capital pools:
1. **Corporate Agribusinesses:** Companies sourcing raw agricultural commodities within the district (e.g., ginning mills, edible oil processors, seed companies, and contract farming integrators such as ITC e-Choupal or Godrej Agrovet). These firms have an existential supply chain interest in preventing farmer default, mitigating crop abandonment, and sustaining catchment production volumes.
2. **Mandatory CSR Allocations:** Under Section 135 of India's Companies Act (2013), eligible corporations must allocate 2% of average net profits to corporate social responsibility. Climate resilience and rural livelihood protection qualify directly under Schedule VII.

**Honesty Note:** We state explicitly in our system documentation, API schemas, and frontend interfaces that this tripartite sponsor mechanism is a **proposed, hypothetical policy structure** designed to de-risk state budgets, not a statutory provision of current PMFBY.

---

### Question 3: Is the prediction per farmer?
**Spatial & Actuarial Answer:**
No. Predictions are made at the **area-level cohort scale** (District $\times$ Crop $\times$ Season $\times$ Sowing Window), adhering to the Notified Area Unit principle established by PMFBY and international agricultural index insurance standards.

**Technical Justification:**
- **Climatic Resolution:** Key macro-climatic drivers (NOAA CPC Oceanic Niño Index anomalies and IMD gridded monsoon rainfall departures) operate at regional and sub-basin scales, not at single-field survey numbers.
- **Moral Hazard Mitigation:** Area-level indexing eliminates asymmetric information and moral hazard: individual farmers cannot artificially induce an area-wide rainfall deficit or El Niño index shift.
- **Micro-Data Unavailability:** Hyper-local individual farm claim microdata does not exist at scale without prohibitive field assessment overhead. Individual quotes ingest specific farm acreage to calculate aggregate sum insured and rupee liability, but the baseline hazard and survival curves remain cohort-level parameters.

---

### Question 4: Why Cox Proportional Hazards and not XGBoost?
**Methodological & Statistical Answer:**
Standard machine learning models like XGBoost or Random Forests are unsuitable for agricultural claim timing for three fundamental reasons:
1. **Right-Censoring Handling:** Agricultural insurance records are heavily right-censored (in our dataset, **87.42% censoring**). If a crop reaches maturity at day 120 without filing a claim, the true time-to-failure is unobserved ($T > 120$). Standard classification or regression algorithms treat censored instances as negative zeros or discard duration altogether, introducing severe survivorship bias. Cox-PH natively models right-censored likelihoods via partial likelihood estimation.
2. **Continuous Temporal Failure Distribution:** Insurers need to know *when* liquidity reserves will be exhausted (Day 30 vs Day 60 vs Day 90) to plan liquid capital calls. Binary classifiers output only a single scalar probability ($P(\text{claim})$), losing all temporal resolution. Cox-PH provides the full survival curve $S(t \mid x) = \exp(-\Lambda_0(t) e^{\beta^\top x})$.
3. **Actuarial Interpretability & Regulatory Defensibility:** Under IRDAI regulatory scrutiny, black-box trees cannot be defended in rate filing. Cox-PH offers clean, log-linear, hazard-ratio interpretability ($\text{HR} = 1.2043$ per $+1.0^\circ\text{C}$ ONI increase, $p = 0.00013$) and allows analytical computation of covariance bands ($\beta \sim \mathcal{N}(\hat{\beta}, \Sigma)$) for actuarial uncertainty quantification.

---

### Question 5: Where did the claims data come from?
**Academic Honesty & Data Provenance Answer:**
Claim-level policy microdata from PMFBY is confidential and legally proprietary to the Government of India and empanelled general insurers; it is not published in open research repositories.

Therefore, claim events and times-to-failure were generated from a **rigorous, documented Data-Generating Process (DGP)** grounded in real historical climate observations:
- **Real Observed Data:** Historical monthly Oceanic Niño Index (ONI) records from the NOAA Climate Prediction Center (1990–2023) and antecedent monsoon rainfall deviations from the India Meteorological Department (IMD).
- **Synthetic DGP:** Claim triggers were simulated using a non-homogeneous Weibull hazard process ($\text{shape } \rho = 1.4$, $\text{scale } \lambda = 0.00015$) conditioned on actual lagged ONI values, historical rainfall deviations, and district/crop fixed effects.
- **Honesty Rule:** All generated metrics, API responses, and database records carry explicit provenance markers (`data_source = "synthetic"`), and persistent "Simulated data" banners are rendered throughout the user interface.

---

### Question 6: How is the premium computed, and which numbers are assumptions?
**Actuarial Formulation Answer:**
The pricing pipeline evaluates four deterministic formulas:
1. **Cumulative Claim Probability:**
   $$P = 1 - S(T_{\text{season}} \mid x) = 1 - \exp\left(-\Lambda_0(T_{\text{season}}) \cdot \exp(\beta^\top x)\right)$$
   where $T_{\text{season}}$ is crop maturity (e.g., 105 days for Soybean, 165 days for Cotton), $\Lambda_0(t)$ is the Breslow cumulative baseline hazard, and $\beta$ represents the fitted Cox coefficients.
2. **Expected Loss (Pure Premium):**
   $$\text{Expected Loss (INR)} = P \times \text{Sum Insured (INR)} \times \text{Severity}$$
3. **Commercial Premium:**
   $$\text{Actuarial Premium (INR)} = \text{Expected Loss} \times (1 + \text{Loading})$$
4. **Funding Allocations:**
   $$\text{Farmer Share} = \min(\text{Premium} \times 0.05, \, \text{Area} \times \text{Farmer Cap})$$
   $$\text{Sponsor Share} = \text{Round}_{\text{paisa}}(\text{Premium} \times 0.30)$$
   $$\text{Government Share} = \text{Premium} - \text{Sponsor Share} - \text{Farmer Share}$$

**Explicit Model Assumptions:**
- **Severity = 60%** (`DEFAULT_SEVERITY = 0.60`): Assumption representing the expected proportion of sum insured forfeited when a drought claim triggers.
- **Safety Loading = 25%** (`DEFAULT_LOADING = 0.25`): Assumption covering insurer underwriting expenses, administrative overhead, and extreme climate volatility capital buffer.
- **Sponsor Contribution = 30%** (Configurable range 25%–35%): Assumption representing hypothetical private/CSR co-financing.
- **Farmer Cap = INR 200/acre** (`farmer_cap_per_acre_inr = 200.0`, controlled by `FARMER_CAP_ENABLED`, default `false`): Optional affordability policy switch.

---

### Question 7: What happens if the proportional-hazards assumption fails?
**Diagnostics & Remediation Answer:**
The proportional hazards assumption posits that covariate hazard ratios remain constant over time ($\frac{\lambda(t \mid x)}{\lambda_0(t)} = e^{\beta^\top x}$, independent of $t$). We rigorously tested this assumption using Schoenfeld partial residual correlation tests:
- **Empirical Test Results:** The global Schoenfeld test yielded a $p$-value of **$0.3557$** (test statistic $0.8530$ on `lagged_oni`, $p = 0.3557$), confirming that the proportional hazards assumption is statistically valid across our rating variables ($p > 0.05$).

**Remediation Protocol If It Fails:**
If a covariate exhibits significant time-varying non-proportionality (e.g., rainfall deficits impacting flowering days 45–75 much more heavily than vegetative days 1–30):
1. **Stratified Cox Regression:** Stratify the baseline hazard across non-proportional discrete variables (e.g., estimating separate baseline hazards $\lambda_{0,k}(t)$ for each crop type or agro-climatic sub-basin).
2. **Time-Varying Covariates:** Introduce step functions or log-time interaction terms: $\beta(t) = \beta_0 + \beta_1 \ln(t)$.
3. **Parametric AFT Models:** Transition to Accelerated Failure Time (AFT) models (e.g., Log-Logistic or Generalized Gamma), which model acceleration of time directly rather than proportional scaling of hazard.

---

### Question 8: How is this different from PMFBY?
**Comparative Policy & Mechanism Table:**

| Dimension | Statutory PMFBY Scheme | AgriRisk AI Platform |
| :--- | :--- | :--- |
| **Primary Goal** | Area-yield insurance with post-harvest claim compensation. | Early-warning climate-teleconnected risk pricing, liquidity reserving, and agronomic advisory. |
| **Claim Assessment** | **Post-harvest Crop Cutting Experiments (CCEs):** 4 cuts per village panchayat, leading to 6–12 month settlement delays. | **Parametric Intra-Season Timing:** Models time-to-failure continuously using Oceanic Niño Index and rainfall departures. |
| **Loss Reserving** | Backward-looking historical average loss ratios (often under-reserving during El Niño shocks). | Forward-looking dynamic reserve estimation with 80% confidence bands across El Niño scenarios. |
| **Financing Structure** | Bipartite subsidy: Farmer pays nominal flat rate (2% Kharif / 1.5% Rabi); balance split 50:50 between Center and State. | **Multi-Tier Co-Financing Catalog:** Official PMFBY rules combined with proposed sponsor schemes; farmer share calculated dynamically with per-acre cap protection. |
| **Farmer Financing** | Upfront lumpsum payment required at enrolment. | Concessionary amortised instalment schedule (4% annual rate cap) spread across the cropping cycle. |
| **Agronomic Linkage** | Insurance operates in a silo detached from agricultural extension services. | Direct automated coupling: high-risk quotes immediately deliver proactive agronomic contingency advisories. |
