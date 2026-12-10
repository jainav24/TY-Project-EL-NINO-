# AgriRisk AI: Actuarial Pricing, Funding Architecture & Register Design Note
**Document Identifier:** `docs/pricing_design.md`  
**Status:** Approved Architecture Specification (Updated with User Amendments)  
**System Version Target:** `v0.2.0`  

---

## 1. Quote Specification: Inputs and Outputs

The quotation engine serves as the inception underwriter for notified area-yield crop insurance. Quotations are evaluated strictly at policy inception ($t = 0$) using only data observed prior to the sowing date.

### 1.1 Input Parameters

| Input Parameter | Data Type | Units / Scale | Sourcing / Validation Rule | Classification |
| :--- | :--- | :--- | :--- | :--- |
| `district` | `string` | 12 pilot districts in Maharashtra | Must belong to calibrated pilot geography (e.g., Akola, Jalna, Beed). | User Input |
| `crop` | `string` | 7 pilot crops | Soybean, Cotton, Pigeon Pea, Jowar, Rice, Gram, Wheat. | User Input |
| `season` | `string` | `Kharif` or `Rabi` | Inferred automatically from crop; validated against agricultural calendar. | Derived |
| `area_acres` | `float` | $\ge 0.5$ acres | Total insured cultivated area for the notified unit holding. | User Input |
| `sowing_date` | `date` | `YYYY-MM-DD` | Inception anchor ($t = 0$). Regional seasonal sowing cutoff enforced. | User Input |
| `sum_insured_per_acre_inr` | `float` | ₹10,000 to ₹100,000 / acre | Empirical scale of finance threshold set by District Level Technical Committee (DLTC). | User Input |
| `financing_term_instalments`| `integer` | 1 to 12 (default: 3) | Number of **monthly** instalments within the active season (multi-season terms out of scope). | User Input |

### 1.2 Output Specification

| Output Parameter | Data Type | Units / Scale | Semantic Definition | Classification |
| :--- | :--- | :--- | :--- | :--- |
| `quote_id` | `string` | Identifier (`Q-XXXXXX`) | Immutable reference key locking all inception terms and assumptions. | System Generated |
| `total_sum_insured_inr` | `float` | INR (₹) | $\text{area\_acres} \times \text{sum\_insured\_per\_acre\_inr}$. | Derived |
| `total_sum_insured_lakh` | `float` | ₹ Lakh ($1\text{ Lakh} = 100,000\text{ INR}$) | Standard macro-actuarial reporting unit. | Derived |
| `observed_oni_at_inception`| `float` | °C anomaly | Latest published NOAA CPC ONI anomaly prior to `sowing_date`. | Observed Data |
| `claim_probability_pct` | `float` | Percentage ($0.0\%$ to $100.0\%$) | Model point estimate: $1 - S(T_{\max} \mid x_{\text{inception}})$. | Model Output |
| `claim_prob_parameter_uncertainty_interval` | `tuple(float, float)`| Percentage ($[P_{10}, P_{90}]$) | 80% parameter-uncertainty interval from coefficient covariance draws. | Model Output |
| `risk_tier` | `integer` | 1, 2, or 3 | Relative climate-hazard multiplier tier relative to crop's neutral baseline. | Derived |
| `risk_tier_label` | `string` | Descriptive category | `Tier 1: Standard Cover`, `Tier 2: Elevated Cover`, `Tier 3: High Risk Cover`. | Derived |
| `mandatory_advisory` | `boolean` | `true` if Tier $\ge 2$, else `false` | Regulatory covenant: cover cannot be refused; high hazard mandates advisory. | Derived Rule |
| `expected_loss_inr` | `float` | INR (₹) | Actuarial burn cost: $\text{Prob} \times \text{Total SI} \times \text{Severity}$. | Derived |
| `gross_premium_inr` | `float` | INR (₹) | $\text{Expected Loss} \times (1 + \text{Loading})$. | Derived |
| `funding_breakdown` | `object` | Table (Govt, CSR, Farmer) | Exact paisa-rounded split with Government residual absorption. | Derived |
| `instalment_schedule` | `array[object]`| Table (Month, Due, Principal, Int) | Amortisation schedule for farmer contribution at capped rate. | Derived |
| `assumptions_disclosed` | `object` | Metadata dictionary | Explicit labels for loss severity, expense loading, and financing cap. | Disclosed Assumptions |
| `data_source` | `string` | Constant: `"synthetic"` | Mandatory regulatory disclosure tag. | System Invariant |

---

## 2. Mathematical Rating Formulations & Worked Numeric Examples

### 2.1 Formal Mathematical Formulations

#### Step 1: Inception Linear Predictor & Survival Probability
For notified unit record $i$ with covariates $x_i$ evaluated at sowing date $t=0$:
$$\eta_i = \beta_{\text{oni}} \cdot \text{ONI}_0 + \beta_{\text{rf}} \cdot \Delta\text{Rain}_0 + \beta_{\text{irr}} \cdot (\text{Irr}_i - 0.20) + \beta_{\text{crop}} + \beta_{\text{season}} + \beta_{\text{dist}}$$

The cumulative baseline hazard up to season termination $T_{\max}$ (physiological maturity cutoff) from the Breslow estimator is $H_0(T_{\max})$. The survival probability is:
$$S(T_{\max} \mid x_i) = \exp\left( -H_0(T_{\max}) \cdot \exp(\eta_i) \right)$$
$$\text{Claim Trigger Probability } P_i = 1 - S(T_{\max} \mid x_i)$$

#### Step 2: 80% Parameter-Uncertainty Interval (Not a Bayesian Credible Band)
To propagate sampling variance of the estimated coefficients $\hat{\beta}$ from the training sample without forward-looking leakage, we sample $M = 1,000$ draws from the asymptotic multivariate normal parameter distribution:
$$\tilde{\beta}^{(m)} \sim \mathcal{N}\left(\hat{\beta}, \hat{\Sigma}_{\beta}\right), \quad m = 1, \dots, M$$
For each draw, compute $\tilde{P}_i^{(m)} = 1 - \exp\left( -H_0(T_{\max}) \cdot \exp(x_i' \tilde{\beta}^{(m)}) \right)$. The 80% parameter-uncertainty interval $[P_{10}, P_{90}]$ is taken as the 10th and 90th empirical percentiles of $\tilde{P}_i^{(m)}$.

> **Important Boundary Specification:** This is an **asymptotic parameter-uncertainty interval** reflecting estimation error in $\hat{\beta}$. It is **not** a Bayesian posterior credible band, and it explicitly **excludes**:
> 1. Uncertainty in the empirical loss severity parameter (fixed assumption at $60\%$).
> 2. Uncertainty in the commercial loading factor (fixed assumption at $25\%$).
> 3. Model misspecification, unobserved micro-topography, or structural regime shifts in regional climate.

#### Step 3: Expected Loss (Burn Cost)
$$\text{Expected Loss (INR)} = P_i \times \text{Total Sum Insured (INR)} \times \text{Loss Severity Factor}$$
*Where:*
- $\text{Total Sum Insured (INR)} = \text{Area (acres)} \times \text{Sum Insured per Acre (INR)}$.
- $\text{Loss Severity Factor} = 0.60$ (Labelled actuarial assumption: $60\%$ average indemnity payout on triggered policies).

#### Step 4: Gross Commercial Premium
$$\text{Gross Premium (INR)} = \text{Expected Loss (INR)} \times (1 + \lambda_{\text{loading}})$$
*Where:*
- $\lambda_{\text{loading}} = 0.25$ (Labelled assumption: $25\%$ commercial loading factor for administrative expenses, capital reserve costs, and underwriting margin).

#### Step 5: Climate-Relative Risk Tier Cut-Offs
Because crops differ fundamentally in physiological season length and baseline water requirements (e.g., Neutral baseline failure probabilities are $9.6\%$ for Soybean, $10.9\%$ for Jowar, $13.4\%$ for Rice, $16.8\%$ for Pigeon Pea, and $17.4\%$ for Cotton), absolute probability thresholds primarily separate crop species rather than climate shocks.

To ensure tiers genuinely measure **climate-induced hazard elevation**, risk tiers are defined on the **Relative Climate Hazard Multiplier ($M_i$)** relative to the identical crop's Neutral baseline probability ($P_{\text{neutral}}$):
$$M_i = \frac{P_i(\text{Prevailing ENSO})}{P_i(\text{Neutral Baseline})}$$

$$\text{Tier} = \begin{cases} 
1 \text{ (Standard Cover)}, & \text{if } M_i < 1.15 \text{ (Hazard elevation } < 15\%) \\ 
2 \text{ (Elevated Cover)}, & \text{if } 1.15 \le M_i < 1.40 \text{ (Hazard elevation } 15\% \text{ to } 40\%) \\ 
3 \text{ (High Risk Cover)}, & \text{if } M_i \ge 1.40 \text{ (Hazard elevation } \ge 40\%) 
\end{cases}$$

*Both the relative multiplier $M_i$ and the absolute trigger probability $P_i$ are displayed side-by-side in all quote ledgers.*

---

### 2.2 Worked Numeric Examples for Scheme Co-Financing & Farmer Contributions

The co-financing architecture supports selecting up to one government scheme ($S_{\text{gov}}$) and one private/sponsor scheme ($S_{\text{priv}}$). When the combined co-financing share $S = S_{\text{gov}} + S_{\text{priv}} > 100\%$, contributions are scaled pro-rata so that the total co-financing subsidy equals exactly $98\%$, leaving a **configured minimum farmer contribution** of $2.0\%$. When $S \le 100\%$, contributions are unadjusted, and if $S = 100\%$, the farmer pays 0% ("No farmer payment due").

#### Optional Policy Switch: `FARMER_CAP_ENABLED`
The statutory per-acre cap ($\text{Area} \times \text{₹}200.00/\text{acre}$) is an **optional policy switch** (`FARMER_CAP_ENABLED`, default `False`):
- **When `FARMER_CAP_ENABLED = False` (Default):** The per-acre cap is not applied. Selected scheme percentages are applied directly as chosen, and the farmer pays the remainder.
- **When `FARMER_CAP_ENABLED = True`:** If the farmer's nominal out-of-pocket payment exceeds the per-acre cap, the cap binds (`cap_applied = True`). Crucially, **the scheme's own percentage is never altered by the cap**. Instead, the excess subsidy is tracked as a separate contribution: **Government Cap Top-Up** (`government_cap_topup` / `cap_topup`). The four parts (Government scheme share, Private scheme share, Government cap top-up, and Farmer net share) sum exactly to the gross commercial premium down to the paisa.

---

#### Reference Case: Akola Soybean Kharif (5.0 acres, Gross Premium ₹13,950.00, PMFME 85.0%)

Below is the worked numeric reference case across both policy switch settings:

##### Setting A: Cap Disabled (`FARMER_CAP_ENABLED = False`, Platform Default)
- **Gross Commercial Premium:** ₹13,950.00
- **Cultivated Area:** 5.0 acres
- **Government Scheme:** PMFME (85.0% share)
- **Private Scheme:** None (0.0% share)
- **Cap Evaluation:** Not applied (`cap_enabled = False`, `cap_applied = False`).
- **Breakdown:**
  - **Government Scheme Share:** $85.00\% = \mathbf{\text{₹}11,857.50}$
  - **Private Scheme Share:** $0.00\% = \mathbf{\text{₹}0.00}$
  - **Government Cap Top-Up:** $0.00\% = \mathbf{\text{₹}0.00}$
  - **Farmer Net Payment:** $15.00\% = \mathbf{\text{₹}2,092.50}$
  - **Total:** $\text{₹}11,857.50 + \text{₹}0.00 + \text{₹}0.00 + \text{₹}2,092.50 = \mathbf{\text{₹}13,950.00}$ ($100.00\%$)

##### Setting B: Cap Enabled (`FARMER_CAP_ENABLED = True`)
- **Gross Commercial Premium:** ₹13,950.00
- **Cultivated Area:** 5.0 acres
- **Per-Acre Statutory Cap:** ₹200.00/acre $\implies \text{Total Cap} = 5.0 \times 200 = \mathbf{\text{₹}1,000.00}$
- **Nominal Farmer Share:** $15.00\% \implies \text{₹}2,092.50$
- **Cap Evaluation:** Nominal farmer payment ₹2,092.50 exceeds cap ₹1,000.00 $\implies$ Cap binds (`cap_applied = True`).
- **Breakdown:**
  - **Government Scheme Share:** $85.00\% = \mathbf{\text{₹}11,857.50}$ *(Scheme percentage is never altered!)*
  - **Private Scheme Share:** $0.00\% = \mathbf{\text{₹}0.00}$
  - **Government Cap Top-Up:** $7.83\% = \mathbf{\text{₹}1,092.50}$
  - **Farmer Net Payment:** $7.17\% = \mathbf{\text{₹}1,000.00}$
  - **Total:** $\text{₹}11,857.50 + \text{₹}0.00 + \text{₹}1,092.50 + \text{₹}1,000.00 = \mathbf{\text{₹}13,950.00}$ ($100.00\%$)

---

#### Example 1: $S$ Below 98% (Unadjusted, Uncapped)
- **Gross Commercial Premium:** ₹10,000.00
- **Cultivated Area:** 10.0 acres
- **Selected Government Scheme:** G2 (50.0% share)
- **Selected Private Scheme:** P2 (30.0% share)
- **Raw Total Scheme Share:** $S = 50.0\% + 30.0\% = 80.0\% \le 100.0\%$
- **Adjustment Flag:** `adjusted = False`
- **Farmer Share %:** $100.0\% - 80.0\% = 20.0\%$
- **Final Monetary Breakdown:**
  - **Government Share:** ₹5,000.00 (50.00%)
  - **Private / Sponsor Share:** ₹3,000.00 (30.00%)
  - **Farmer Net Payment:** ₹2,000.00 (20.00%)
- **Balance Verification:**
  $$\text{₹}5,000.00 + \text{₹}3,000.00 + \text{₹}2,000.00 = \text{₹}10,000.00 \quad (\text{Exact down to the paisa})$$

---

#### Example 2: $S$ Above 100% (Adjusted Pro-Rata with Configured Minimum Farmer Contribution)
- **Gross Commercial Premium:** ₹10,000.00
- **Cultivated Area:** 5.0 acres
- **Selected Government Scheme:** G10 (70.0% share)
- **Selected Private Scheme:** P10 (40.0% share)
- **Raw Total Scheme Share:** $S = 70.0\% + 40.0\% = 110.0\% > 100.0\%$
- **Adjustment Flag:** `adjusted = True`
- **Configured Minimum Farmer Contribution:** $2.0\%$ (₹200.00)
- **Available Co-Financing Budget:** $98.0\%$ (₹9,800.00)
- **Pro-Rata Scaling Factor:**
  $$\alpha = \frac{98.0}{110.0} = \frac{49}{55} \approx 0.890909...$$
- **Scaled Scheme Percentages:**
  - Scaled Government %: $\text{round}(70.0 \times \alpha) = 62.36\%$
  - Scaled Private %: $98.0\% - 62.36\% = 35.64\%$
- **Monetary Allocation (Exact Paisa Arithmetic):**
  - **Farmer Net Share:** $\text{round}(10,000.00 \times 0.02) = \mathbf{\text{₹}200.00}$ ($2.00\%$)
  - **Private Share:** $\text{round}(10,000.00 \times 0.3564) = \mathbf{\text{₹}3,564.00}$ ($35.64\%$)
  - **Government Share (Residual Rule):**
    $$\text{Govt} = 10,000.00 - 3,564.00 - 200.00 = \mathbf{\text{₹}6,236.00} \quad (62.36\%)$$
- **Cap Evaluation:** Farmer payment ₹200.00 $\le$ Cap ₹1,000.00 $\implies$ Cap does NOT bind (`cap_applied = False`).
- **Balance Verification:**
  $$\text{₹}6,236.00 + \text{₹}3,564.00 + \text{₹}200.00 = \mathbf{\text{₹}10,000.00} \quad (\text{Exact down to } 0.00\text{ paise})$$

---

#### Example 3: Statutory Cap Binding When Enabled (`FARMER_CAP_ENABLED = True`)
- **Gross Commercial Premium:** ₹30,000.00
- **Cultivated Area:** 2.0 acres
- **Per-Acre Statutory Cap:** ₹200.00/acre $\implies \text{Total Cap} = 2.0 \times 200 = \mathbf{\text{₹}400.00}$
- **Selected Government Scheme:** G1 (55.0% share)
- **Selected Private Scheme:** P1 (25.0% share)
- **Raw Total Scheme Share:** $S = 55.0\% + 25.0\% = 80.0\% \le 100.0\%$
- **Adjustment Flag:** `adjusted = False`
- **Initial Farmer Share:** $20.0\% \implies \text{round}(30,000.00 \times 0.20) = \text{₹}6,000.00$
- **Cap Evaluation & Separation:**
  - Initial Farmer share ₹6,000.00 strictly exceeds statutory cap of ₹400.00.
  - **Farmer Final Share:** Clamped to $\mathbf{\text{₹}400.00}$ ($1.33\%$).
  - `cap_applied = True`.
- **Monetary Allocation:**
  - **Government Scheme Share:** $\mathbf{\text{₹}16,500.00}$ ($55.00\%$, strictly unaltered by cap)
  - **Private Scheme Share:** $\mathbf{\text{₹}7,500.00}$ ($25.00\%$)
  - **Government Cap Top-Up:** $\mathbf{\text{₹}5,600.00}$ ($18.67\%$)
  - **Farmer Final Share:** $\mathbf{\text{₹}400.00}$ ($1.33\%$)
- **Balance Verification:**
  $$\text{₹}16,500.00 + \text{₹}7,500.00 + \text{₹}5,600.00 + \text{₹}400.00 = \mathbf{\text{₹}30,000.00} \quad (\text{Exact balance})$$

---

### 2.3 Official Rule-Based Co-Financing: PMFBY Formulation & Worked Examples

#### 1. PMFBY Operational Guideline Architecture
Under Pradhan Mantri Fasal Bima Yojana (PMFBY), premium co-financing follows statutory operational guidelines rather than ad-hoc fixed percentages:
- **Farmer Guideline Contribution Rate ($R_{\text{farmer}}$):**
  - Kharif Foodgrains & Oilseeds (Soybean, Pigeon Pea, Jowar, Rice): $2.0\%$ of Sum Insured
  - Rabi Foodgrains & Oilseeds (Gram, Wheat): $1.5\%$ of Sum Insured
  - Commercial & Horticultural Crops (Cotton): $5.0\%$ of Sum Insured
- **Farmer Guideline Share:** $\text{Farmer Guideline Amount} = R_{\text{farmer}} \times \text{Sum Insured}$.
- **Total Subsidy:** $\text{Subsidy} = \text{Premium} - \text{Farmer Guideline Amount}$.
- **Central Premium Rate Cap:**
  - Un-irrigated holdings ($\text{irrigated\_fraction} < 0.50$): Cap rate $C = 30\%$ of Sum Insured.
  - Irrigated holdings ($\text{irrigated\_fraction} \ge 0.50$): Cap rate $C = 25\%$ of Sum Insured.
  - *Assumption note:* Holdings with $\ge 50\%$ irrigation coverage are classified as irrigated (`irrigated_threshold = 0.50`).
  - *Actuarial assumption note:* In this platform, the model-derived gross premium is treated as the actuarial premium rate for PMFBY subsidy calculations.
- **Subsidy Sharing & Excess Absorption:**
  - Central share is $50\%$ of the subsidy, subject to the rate cap:
    $$\text{Centre Subsidy} = \min\left(0.50 \times \text{Subsidy}, \; 0.50 \times (C \times \text{Sum Insured} - \text{Farmer Guideline Amount})\right)$$
  - Any excess subsidy above the Central cap is **borne 100% by the State Government**:
    $$\text{State Subsidy} = \text{Subsidy} - \text{Centre Subsidy}$$
- **Private Scheme Co-Financing Offset:**
  - When a private/sponsor co-financing scheme ($S_{\text{priv}}$) is selected alongside PMFBY:
    $$\text{Private Contribution} = \min(S_{\text{priv}} \times \text{Premium}, \; \text{Farmer Guideline Amount})$$
    $$\text{Farmer Net Payable} = \text{Farmer Guideline Amount} - \text{Private Contribution}$$
  - The private contribution strictly offsets the farmer's share, leaving Centre and State subsidy allocations unchanged.
  - If private co-financing covers $100\%$ of the farmer guideline share, **Farmer Net Payable drops to ₹0.00**.
  - In that case, no instalment schedule is generated (empty schedule `[]`), and Step 4 displays *"No farmer payment due"*.

#### Worked Example 4: PMFBY on High-Rate Crop (Cotton, Centre Cap Binds)
- **Crop:** Cotton (Commercial crop $\implies R_{\text{farmer}} = 5.0\%$)
- **Season:** Kharif, Unirrigated ($\text{irrigated\_fraction} = 0.20 \implies C = 30\%$)
- **Sum Insured:** ₹150,000.00
- **Gross Premium:** ₹48,000.00 (Premium rate = $32.0\% > 30\%$ cap)
- **Farmer Guideline Share:** $5.0\% \times \text{₹}150,000 = \text{₹}7,500.00$
- **Total Subsidy:** $\text{₹}48,000.00 - \text{₹}7,500.00 = \text{₹}40,500.00$
- **Centre Cap Evaluation:**
  - Cap amount at $30\%$: $30\% \times \text{₹}150,000 = \text{₹}45,000.00$
  - Maximum subsidy eligible for 50:50 sharing: $\text{₹}45,000.00 - \text{₹}7,500.00 = \text{₹}37,500.00$
  - Centre Share: $50\% \times \text{₹}37,500.00 = \mathbf{\text{₹}18,750.00}$ (Cap binds: `centre_cap_binds = True`)
  - State Share: Absorbs remaining subsidy $\text{₹}40,500.00 - \text{₹}18,750.00 = \mathbf{\text{₹}21,750.00}$ ($18,750 + 3,000$ excess)
  - Farmer Payable: $\mathbf{\text{₹}7,500.00}$
- **Balance Verification:**
  $$\text{₹}18,750.00 + \text{₹}21,750.00 + \text{₹}7,500.00 = \mathbf{\text{₹}48,000.00} \quad (\text{Exact balance down to paisa})$$

#### Worked Example 5: PMFBY on Realistic Model Rate (Soybean) + Private Co-Financing Offset
- **Crop:** Soybean (Kharif foodgrain/oilseed $\implies R_{\text{farmer}} = 2.0\%$)
- **Season:** Kharif, Unirrigated ($\text{irrigated\_fraction} = 0.20 \implies C = 30\%$)
- **Sum Insured:** ₹150,000.00
- **Gross Premium:** ₹12,600.00 (Premium rate = $8.4\% < 30\%$ cap)
- **Farmer Guideline Share:** $2.0\% \times \text{₹}150,000 = \text{₹}3,000.00$
- **Total Subsidy:** $\text{₹}12,600.00 - \text{₹}3,000.00 = \text{₹}9,600.00$
- **Centre / State 50:50 Sharing:**
  - Centre Share: $50\% \times \text{₹}9,600.00 = \mathbf{\text{₹}4,800.00}$ (`centre_cap_binds = False`)
  - State Share: $50\% \times \text{₹}9,600.00 = \mathbf{\text{₹}4,800.00}$
- **Private Scheme Offset (P7, 35% nominal share):**
  - Nominal private contribution: $35\% \times \text{₹}12,600 = \text{₹}4,410.00$
  - Capped to PMFBY farmer share: $\min(\text{₹}4,410.00, \; \text{₹}3,000.00) = \mathbf{\text{₹}3,000.00}$
  - Private unused budget: $\text{₹}4,410.00 - \text{₹}3,000.00 = \text{₹}1,410.00$
  - Farmer Net Payable: $\text{₹}3,000.00 - \text{₹}3,000.00 = \mathbf{\text{₹}0.00}$
  - Instalment Schedule: `[]` (Empty; Step 4 displays *"No farmer payment due"*)
- **Balance Verification:**
  $$\text{₹}4,800.00 + \text{₹}4,800.00 + \text{₹}3,000.00 + \text{₹}0.00 = \mathbf{\text{₹}12,600.00} \quad (\text{Exact balance down to paisa})$$

---

## 3. Instalment Financing Method & Mid-Season Claim Protocol

### 3.1 Term Scope & Interest Rates
- **Financing Scope:** Monthly instalments within the single active crop season ($N \in [1, 12]$). Multi-year or multi-season financing is **strictly out of scope**.
- **Interest Rate Configuration:**
  - `INSTALMENT_RATE_DEFAULT_PCT`: **$4.0\%$ per annum** (Minimal interest for rural smallholders).
  - `INSTALMENT_RATE_CAP_PCT`: **$10.0\%$ per annum** (Statutory hard upper ceiling in config).
- **Worked Example Assumption:** The worked schedule below uses the **$4.0\%$ default rate**.

### 3.2 Hand-Computed Monthly Amortisation Schedule ($P = \text{₹}500.00$, $N = 3\text{ months}$, $R = 4.0\%$ p.a.)

1. **Monthly Rate:**
   $$r = \frac{0.04}{12} = 0.00333333$$
2. **Monthly Annuity Factor:**
   $$(1 + r)^{-3} = (1.00333333)^{-3} \approx 0.990098$$
   $$\frac{r}{1 - (1 + r)^{-3}} = \frac{0.00333333}{0.009902} \approx 0.335565$$
   $$A = 500.00 \times 0.335565 = \mathbf{\text{₹}167.78\text{ per month}}$$

3. **Verifiable Amortisation Ledger:**

| Instalment | Opening Balance (₹) | Scheduled Payment $A$ (₹) | Interest Portion $I_t = B_{t-1} \cdot r$ (₹) | Principal Repaid $P_t = A - I_t$ (₹) | Closing Balance $B_t$ (₹) | Status |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Month 1** | ₹500.00 | ₹167.78 | $500.00 \times 0.003333 = \text{₹}1.67$ | $167.78 - 1.67 = \text{₹}166.11$ | ₹333.89 | Due Day 30 |
| **Month 2** | ₹333.89 | ₹167.78 | $333.89 \times 0.003333 = \text{₹}1.11$ | $167.78 - 1.11 = \text{₹}166.67$ | ₹167.22 | Due Day 60 |
| **Month 3** | ₹167.22 | ₹167.78 | $167.22 \times 0.003333 = \text{₹}0.56$ | $167.78 - 0.56 = \text{₹}167.22$ | **₹0.00** | Due Day 90 |
| **Total** | — | **₹503.34** | **₹3.34** | **₹500.00** | — | Fully Amortised |

*(Total financing charge across the entire Kharif season is only ₹3.34).*

### 3.3 Mid-Season Claim Trigger Protocol (Unpaid Instalments Covenant)
If a notified area-yield crop failure event triggers while instalment payments remain outstanding:
1. **No Policy Cancellation:** Failure to clear pending future instalments **never invalidates or cancels coverage**.
2. **Settlement Offset Rule:** The outstanding unpaid principal balance is automatically deducted from the final insurance claim trigger settlement amount disbursed to the producer group or bank account.
3. **No Penalty Escalation:** Default interest rates or acceleration penalties cannot be levied against the farmer.

---

## 4. Database & Storage Schema Specification

```mermaid
erDiagram
    QUOTES ||--o| POLICIES : binds_into
    POLICIES ||--|{ INSTALMENTS : schedules
    POLICIES ||--o{ SIMULATED_OUTCOMES : tracks

    QUOTES {
        string quote_id PK
        string district
        string crop
        string season
        int year
        float area_acres
        date sowing_date
        float sum_insured_per_acre_inr
        float total_sum_insured_inr
        float observed_oni_at_inception
        string oni_period_source
        float claim_prob_point_pct
        float claim_prob_ci_low_pct
        float claim_prob_ci_high_pct
        int risk_tier
        string risk_tier_label
        boolean mandatory_advisory
        float expected_loss_inr
        float gross_premium_inr
        float govt_share_inr
        float csr_share_inr
        float farmer_share_inr
        boolean farmer_cap_bound
        timestamp created_at
        timestamp expires_at
        string status
    }

    POLICIES {
        string policy_id PK
        string quote_id FK
        string district
        string crop
        string season
        int year
        float area_acres
        float total_sum_insured_inr
        float gross_premium_inr
        float farmer_premium_inr
        int risk_tier
        string status
        timestamp issued_at
        string area_level_notice
        string data_source
    }

    INSTALMENTS {
        string instalment_id PK
        string policy_id FK
        int instalment_number
        date due_date
        float opening_balance_inr
        float payment_amount_inr
        float principal_amount_inr
        float interest_amount_inr
        float closing_balance_inr
        string payment_status
    }

    SIMULATED_OUTCOMES {
        string outcome_id PK
        string policy_id FK
        boolean event_triggered
        int trigger_day_since_sowing
        string failure_stage
        float simulated_claim_inr
        timestamp recorded_at
    }
```

---

## 5. Quote Validity, Inception Locks & Post-Issue Climate Updates

1. **Inception Lock Principle:** A generated quote is valid for **14 calendar days** or until the regional sowing cutoff date. It permanently locks the latest NOAA CPC ONI observation available prior to sowing.
2. **Post-Issue ONI Shifts:** If Pacific SST anomalies warm or cool mid-season (e.g., ONI shifts from $+1.1^\circ\text{C}$ to $+2.3^\circ\text{C}$), the issued policy's premium, farmer share, and coverage terms **remain permanently locked**. Insurers cannot retrospectively demand premium increases.
3. **Dynamic Reserving:** Macro liquidity reserve estimates in **Data Analysis & Scenario Lab** update dynamically to reflect aggregate portfolio solvency requirements.

---

## 6. Model Boundaries & Ethical Safeguards (What the Model Cannot Do)

1. **Area-Yield Risk, Not Individual Farmer Rating:** Evaluated exclusively at the notified area level ($\text{District} \times \text{Crop}$).
2. **Synthetic Claim Provenance:** All claim trigger events are simulated from a calibrated Weibull survival DGP. UI badges persist `data_source = "synthetic"`.
3. **Severity is a Labelled Actuarial Assumption:** Payout indemnity is fixed at an empirical average of $60\%$ of Sum Insured.
4. **Trigger Timing, Never Bureaucratic Delay:** The model predicts biological claim trigger timing, not administrative settlement or bank transfer delay.
5. **Hypothetical Funding Architecture:** The 65/30/5 split is a proposed research architecture, not statutory PMFBY policy.

---

## 7. Complete Number Inventory & Self-Check

Every numeric figure appearing in this design specification is categorized below:

| Value | Appearance in Doc | Category | Exact Source / Formulation |
| :--- | :--- | :--- | :--- |
| **5.0 acres** | Worked Example 1 | **User Input** | Holding size entered in `/quote` form. |
| **₹30,000 / acre** | Worked Example 1 | **User Input** | Sum insured per acre from DLTC norms. |
| **₹150,000.00** | Worked Example 1 | **Derived** | $5.0\text{ acres} \times \text{₹}30,000$. |
| **12.45% (0.1245)** | Worked Example 1 | **Illustrative Input** | Synthetic input used to verify arithmetic mechanics. |
| **[10.80%, 14.15%]**| Worked Example 1 | **Illustrative Input** | Parameter-uncertainty interval for Example 1. |
| **9.60% (0.096)** | Worked Example 1 | **Model Output** | Calibrated Neutral baseline probability for Soybean ($T_{\max} = 105\text{ d}$). |
| **1.297x** | Worked Example 1 | **Derived** | Relative climate hazard multiplier: $12.45\% / 9.60\%$. |
| **60.0% (0.60)** | Throughout | **Assumption** | Mean loss severity on triggered policies (`LOSS_SEVERITY_PCT`). |
| **25.0% (0.25)** | Throughout | **Assumption** | Commercial loading factor (`PREMIUM_LOADING_FACTOR`). |
| **₹11,205.00** | Worked Example 1 | **Derived** | $0.1245 \times \text{₹}150,000 \times 0.60$. |
| **₹14,006.25** | Worked Example 1 | **Derived** | $\text{₹}11,205.00 \times 1.25$. |
| **65.0%** | Throughout | **Config Assumption** | Nominal Government share (`FUNDING_GOVT_PCT`). |
| **30.0%** | Throughout | **Config Assumption** | Nominal CSR Sponsor share (`FUNDING_CSR_PCT`). |
| **5.0%** | Throughout | **Derived Rule** | Unconstrained nominal farmer share: $100\% - 65\% - 30\%$. |
| **₹200.00 / acre** | Throughout | **Config Assumption** | Statutory farmer cap per acre (`FARMER_CAP_PER_ACRE_INR`). |
| **₹500.00** | Worked Example 1 | **Config Rule** | Enforced cap: $\min(\text{₹}700.31, \text{₹}500.00)$. |
| **₹4,201.88** | Worked Example 1 | **Derived** | CSR share: $\text{round}(14,006.25 \times 0.30)$. |
| **₹9,304.37** | Worked Example 1 | **Derived** | Government residual: $14,006.25 - 4,201.88 - 500.00$. |
| **0.333%** | Worked Example 1 | **Derived** | Farmer share of SI: $\text{₹}500 / \text{₹}150,000$ (vs PMFBY 2.0%). |
| **₹36,000.00** | Worked Example 2 | **Derived** | $2.0\text{ acres} \times \text{₹}18,000$. |
| **8.40% (0.084)** | Worked Example 2 | **Illustrative Input** | Neutral failure probability for Gram ($T_{\max} = 110\text{ d}$). |
| **₹113.40** | Worked Example 2 | **Derived** | Farmer 5% share on ₹2,268.00 gross (below ₹400 cap). |
| **₹680.40** | Worked Example 2 | **Derived** | CSR 30% share on ₹2,268.00 gross. |
| **₹1,474.20** | Worked Example 2 | **Derived** | Government 65% residual share on ₹2,268.00 gross. |
| **4.0% p.a.** | Throughout | **Config Assumption** | Default annual financing interest rate (`INSTALMENT_RATE_DEFAULT_PCT`). |
| **10.0% p.a.** | Throughout | **Config Assumption** | Upper statutory cap on financing rate (`INSTALMENT_RATE_CAP_PCT`). |
| **₹167.78 / month** | Section 3.2 | **Derived** | Monthly annuity payment for ₹500 balance over 3 months at 4.0% p.a. |
| **₹3.34** | Section 3.2 | **Derived** | Total cumulative financing charge across 3 months. |
| **14 days** | Section 5 | **Policy Rule** | Quote expiration window prior to sowing cutoff. |

---

## 8. Screen Hierarchy & Navigation Architecture

The AgriRisk AI platform routes:
- `/quote` (or `/apply`): Apply & Quote Underwriting Module (5-Step Flow)
  - **Step 1:** Personal Details (Applicant Registration/Sign-In, Demographic Profile, Land Reference, Consent)
  - **Step 2:** Holding Details (District, Crop, Sowing Date, Cultivated Area, Scale of Finance Sum Insured)
  - **Step 3:** Risk & Premium (Survival Curve, Relative Climate Hazard Multiplier Tier, Actuarial Premium)
  - **Step 4:** Choose Schemes (Official Rule-Based, Linked Programmes, & Custom Co-Financing Catalog)
  - **Step 5:** Funding & Instalments (Funding Split, Monthly Instalment Amortisation, Issue Policy, Public Policy Identifier)
- `/policies`: Area-Yield Policy Register Ledger (Insurer / Underwriter view with email masking)
- `/analysis`: Data Analysis & Scenario Lab (Portfolio Overview + Climate Stress-Testing)
- `/advisory`: Public Farmer Early-Warning Advisory (No login required)
- `/model-card`: Actuarial Model Card & Validation Report (Fed dynamically from `metrics.json`)
- `/account`: User Profile, My Policies, and Self-Serve Account Deletion

---

## 9. Applicant Identification, Account Security & Privacy Architecture

### 9.1 Data Models (SQLAlchemy ORM)

```mermaid
erDiagram
    USERS ||--o{ SESSIONS : "has active"
    USERS ||--o{ POLICIES : "owns"

    USERS {
        string id PK "UUID4"
        string name "Applicant full name (Unicode/Devanagari supported)"
        string email UK "Unique lowercase email"
        string password_hash "Argon2id hash"
        string role "farmer or insurer"
        timestamp created_at "Account creation UTC"
        timestamp consent_at "Consent agreement UTC"
        string consent_text_version "v1.0"
    }

    SESSIONS {
        string id PK "SHA-256 hash of random session token"
        string user_id FK "References users.id (ON DELETE CASCADE)"
        timestamp created_at "Session creation UTC"
        timestamp expires_at "Session expiration (7-day window)"
        string ip_address "Client IP address"
    }

    POLICIES {
        string policy_id PK "Internal unique ID (POL-XXXXXXXX)"
        string public_policy_id UK "Public ID (AGR-<YYYY>-<6 chars>)"
        string user_id FK "References users.id (ON DELETE SET NULL)"
        string quote_id FK "References quotes.quote_id"
        string district "Notified district"
        string crop "Notified crop"
        float total_sum_insured_inr "Total Sum Insured"
        float gross_premium_inr "Gross Premium"
        float farmer_premium_inr "Farmer Net Premium"
        string status "Active / Claimed"
    }
```

### 9.2 Public Policy Identifier Format
To provide farmers with a clean, unambiguous policy identifier suitable for documentation, receipts, and SMS/display, every issued policy receives a server-generated `public_policy_id`:
- **Format:** `AGR-<issue_year>-<6 chars>` (e.g., `AGR-2026-K9H3PX`).
- **Alphabet:** 31 alphanumeric characters (`ABCDEFGHJKMNPQRSTUVWXYZ23456789`), explicitly omitting ambiguous glyphs: `0` (zero), `O` (capital O), `1` (one), `I` (capital I), and `L` (capital L).

### 9.3 Cryptography & Anti-Enumeration Safeguards
1. **Argon2id Password Hashing:** Configured with `time_cost=2`, `memory_cost=65536` (64 MB), `parallelism=1`, and `hash_len=32`.
2. **Constant-Time Dummy Verification:** When a login attempt specifies an unrecognized email address, a precomputed dummy Argon2id hash is verified so the computational response time matches that of a valid account, defeating timing side-channel account enumeration.
3. **Session Token Hashing:** High-entropy random session tokens generated by `secrets.token_urlsafe(32)` are hashed via SHA-256 prior to database persistence. Raw tokens are stored exclusively in client-side HttpOnly SameSite=Lax cookies.
4. **Brute-Force Rate Limiting & Lockout:** In-memory tracking keys on `(IP, email)` (5 failed attempts $\implies$ 5-minute lockout) and per-IP (20 failed attempts $\implies$ 15-minute lockout). Successful login clears counters.
5. **ID Secrecy & 404 Status:** Policy detail lookups for policies registered to another user return `HTTP 404 Not Found` (never `403 Forbidden`).
6. **Self-Serve Account Erasure:** Calling `DELETE /auth/me` with password verification permanently deletes the user account and active sessions, while setting `user_id = NULL` on issued policies to preserve actuarial ledger integrity without retaining personal data.
