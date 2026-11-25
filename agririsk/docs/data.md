# Data Architecture & Data-Generating Process (DGP)

## 1. Unit of Analysis
In PMFBY (Pradhan Mantri Fasal Bima Yojana), agricultural insurance operates on an **area-yield index framework**, not an individual indemnity contract. The insured unit is a **Notified Insurance Unit (IU)** (district or taluka/tehsil).

$$\text{Unit of Analysis} = \text{District} \times \text{Crop} \times \text{Season} \times \text{Year}$$

Each record in `data/processed/policies.parquet` represents one notified crop-season area pool. All derived claim numbers represent aggregated district-crop pool losses rather than individual farmer policies.

---

## 2. Real vs. Simulated Data Disclosure
In accordance with technical defensibility and non-negotiable honesty rules:
- **NOAA CPC ONI (Oceanic Niño Index)**: **Real public data**. Monthly 3-month running anomalies in the Niño 3.4 region fetched directly from NOAA Climate Prediction Center (`oni.ascii.txt`) and cached in `data/raw/oni.txt`.
- **District Antecedent Rainfall**: **Climatologically calibrated simulated series** with empirical district normals (Vidarbha 800–1050 mm, Marathwada 670–890 mm) and verified negative ENSO correlation ($\rho \approx -0.55$).
- **PMFBY Claim Records**: **Simulated (Synthetic)**. PMFBY claim-level microdata and unit-area loss trigger logs are strictly proprietary to state governments and empaneled general insurance companies and are **not public**. Claims are generated via a fully documented, mathematically defensible Weibull proportional hazards data-generating process.
- **Labeling**: Every simulated record explicitly carries `data_source = "synthetic"`, and any UI or API representation surfaces a visible "Simulated data" label.

---

## 3. Time Scale, Loss Event, and Right-Censoring
- **Time Origin ($t = 0$)**: Notified sowing date (Kharif median June 20; Rabi median October 15, with district calendar jitter independent of monsoon onset).
- **Time to Event ($T$)**: Elapsed integer days since sowing date until the **crop-failure claim trigger** occurs.
- **Loss Trigger vs. Settlement Delay**: The event indicator measures the occurrence of an in-season crop-loss claim trigger (mid-season localized moisture calamity or terminal threshold yield shortfall). **This is NOT the time to claim settlement, adjudication, or DBT bank payout.** Administrative PMFBY disbursement delays (often 6–12 months post-harvest) occur downstream of the field loss event.
- **Administrative Right-Censoring ($C_{\text{admin}}$)**: Crop physiological harvest maturity:
  - Soybean: 105 days
  - Rabi Gram (Chickpea): 110 days
  - Kharif / Rabi Jowar (Sorghum): 115 days
  - Rabi Wheat: 120 days
  - Kharif Rice: 135 days
  - Pigeon Pea (Tur): 160 days
  - Cotton: 165 days
- **Random Right-Censoring ($C_{\text{random}}$)**: $4\%$ of units randomly experience administrative boundary dropout or unnotified acreage withdrawal:
  $$C_{\text{random}} \sim \text{Uniform}(10, C_{\text{admin}})$$
- **Observed Duration**:
  $$T_{\text{obs}} = \min(T_{\text{event}}, C_{\text{admin}}, C_{\text{random}}), \quad \delta = \mathbb{I}(T_{\text{event}} \le \min(C_{\text{admin}}, C_{\text{random}}))$$

---

## 4. Mathematical DGP Specification
The survival times follow a **Weibull Proportional Hazards Model**:

$$h(t \mid x) = \lambda \rho t^{\rho - 1} \exp(x^\top \beta)$$

### Baseline Parameters
- **Shape $\rho = 1.4 > 1$**: Hazard monotonically increases through the crop cycle as vegetative, flowering, and grain/pod-filling stages face compounding moisture stress.
- **Scale $\lambda = 0.00015$**: Calibrated baseline parameters yield the following un-covariate-adjusted failure probabilities at harvest maturity $C_{\text{admin}}$ ($P_0(T \le C_{\text{admin}}) = 1 - \exp(-\lambda C_{\text{admin}}^\rho)$):
  - Soybean (105 d): **$9.61\%$**
  - Rabi Gram (110 d): **$10.23\%$**
  - Jowar (115 d): **$10.86\%$**
  - Rabi Wheat (120 d): **$11.49\%$**
  - Kharif Rice (135 d): **$13.42\%$**
  - Pigeon Pea (160 d): **$16.75\%$**
  - Cotton (165 d): **$17.43\%$**

### Covariates and Ground-Truth Coefficients ($\beta$)
$$x^\top \beta = \beta_{\text{oni}} \cdot \text{lagged\_oni} + \beta_{\text{rf}} \cdot \text{ant\_rf\_dev} + \beta_{\text{irr}} \cdot \text{irr\_frac} + \beta_{\text{season}} + \beta_{\text{crop}} + \alpha_{\text{district}}$$

| Parameter | Value | Definition & Physical Rationale |
| :--- | :--- | :--- |
| $\beta_{\text{lagged\_oni}}$ | **$+0.45$** | 3-month running mean ONI ending the month prior to sowing. Positive ONI (El Niño warming) elevates failure hazard. |
| $\beta_{\text{antecedent\_rf}}$ | **$-0.015$** | % departure of 60-day pre-sowing rainfall from 30-year normal. Moisture deficit increases hazard. |
| $\beta_{\text{irrigated\_fraction}}$ | **$-0.75$** | Irrigated cropped fraction ($0.02$ to $0.95$). Irrigation provides buffering capacity against moisture stress. |
| $\beta_{\text{season\_rabi}}$ | **$-0.20$** | Rabi season indicator (Kharif reference $= 0.0$). Rabi relies on residual post-monsoon subsoil moisture and higher irrigation. |
| $\beta_{\text{crop}}$ | Categorical | Soybean reference: $0.0$<br>Cotton: $+0.15$<br>Kharif Rice: $+0.20$<br>Pigeon Pea: $-0.10$<br>Rabi Wheat: $-0.10$<br>Rabi Gram: $-0.15$<br>Kharif Jowar: $-0.30$<br>Rabi Jowar: $-0.35$ |
| $\alpha_{\text{district}}$ | $\pm 0.25$ | District fixed effect drawn from $\text{Normal}(0, 0.15^2)$ truncated at $[-0.25, +0.25]$ (Akola reference $= 0.0$). |

### Inversion Sampling
For uniform variate $U \sim \text{Uniform}(0, 1)$:
$$T_{\text{event}} = \left( \frac{-\ln(U)}{\lambda \exp(x^\top \beta)} \right)^{1/\rho}$$

---

## 5. Temporal Leakage Defense & Sowing Date Constraint
- **Target Leakage Prohibition**: In-season monsoon rainfall (July–September) is the primary physical determinant of terminal crop yield in rainfed agriculture. However, **in-season rainfall cannot be used as an inception rating covariate at $t=0$** because it has not yet occurred. Using future rainfall would create massive forward-looking data leakage.
- **Antecedent Rainfall Departure**: Used strictly as an observable pre-inception soil-moisture proxy, computed from the 60-day window preceding sowing.
- **Climatological Normal Calculation**: 30-year rolling normals are calculated strictly using years $y_{\text{hist}} < y_{\text{current}}$, never peeking into current or future years.
