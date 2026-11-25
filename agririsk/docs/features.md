# Feature Engineering & Leakage-Free Audit Trail

Every rating covariate used for survival modelling and actuarial reserving is strictly bounded by the policy inception boundary ($t = 0$, the notified sowing date).

---

## 1. Feature Registry & Audit Trail

| Feature | Definition | Maximum Lag Relative to Sowing Date | Actuarial & Physical Rationale |
| :--- | :--- | :--- | :--- |
| **`oni_lag1`** | NOAA CPC ONI anomaly for month $m - 1$ | `sowing_date - 1 month` | Most recent complete monthly equatorial Pacific SST anomaly before crop planting. |
| **`oni_lag2`** | NOAA CPC ONI anomaly for month $m - 2$ | `sowing_date - 2 months` | Preceding monthly state for ENSO velocity tracking. |
| **`oni_lag3`** | NOAA CPC ONI anomaly for month $m - 3$ | `sowing_date - 3 months` | Baseline boundary for 3-month rolling ocean-atmosphere index. |
| **`oni_3m_mean`** | Mean of `oni_lag1`, `lag2`, `lag3` (e.g., mean of JJA, JAS, ASO for Nov sowing) | `sowing_date - 1 month` | Standard official metric for ENSO categorization; primary single climate rating covariate ingested by the Cox model. |
| **`latest_observed_oni`** | Most recent published NOAA CPC row anomaly (e.g., +2.46 °C, ASO 2026) | `Latest cache row` | Real-time monitoring anchor displayed to insurers and underwriters alongside the model feature. |
| **`risk_multiplier`** | Claim probability divided by claim probability at ONI 0 for the same holding | Inception rating metric | Renamed from "hazard multiplier" to reflect bounded cumulative claim probability ratio rather than instantaneous hazard rate. Hazard ratio ($\exp(\beta)$) is retained strictly for model card parameter coefficients. |
| **`enso_phase_at_inception`** | Categorical: `El Niño` ($\ge +0.5^\circ\text{C}$), `La Niña` ($\le -0.5^\circ\text{C}$), `Neutral` | `sowing_date - 1 month` | Standard NOAA CPC classification defining the prevailing macro-climatic hazard regime at policy underwriting. |
| **`enso_trend_lag`** | Lagged momentum: $\text{oni\_lag1} - \text{oni\_lag3}$ | `sowing_date - 1 month` | Forecast-style trajectory proxy (warming vs. cooling momentum) derived purely from backward-looking data without lookahead. |
| **`preseason_rain_dev_pct`** | % departure of 60-day pre-sowing rainfall from 30-year historical normal | `sowing_date - 1 day` | Observable soil moisture pre-condition proxy. 30-year normal is computed strictly using years $< y_{\text{record}}$ to avoid future climatological leakage. |
| **`irrigated_fraction`** | Proportion of district-crop acreage with assured irrigation ($0.02 - 0.95$) | `sowing_date` (Known agro-statistic) | Measures infrastructural resilience: irrigated crops suffer substantially lower failure rates during rain deficits. |
| **`crop`** | Insured crop variety (Soybean, Cotton, Rice, Jowar, Pigeon Pea, Gram, Wheat) | `sowing_date` (Policy schedule) | Controls for rooting depth, transpiration demand, and physiological vulnerability. |
| **`season`** | `Kharif` (monsoon) vs. `Rabi` (post-monsoon) | `sowing_date` (Policy schedule) | Accounts for seasonal meteorological dependency (monsoon variability vs. subsoil residual moisture). |
| **`district`** | Pilot district (12 Maharashtra districts) | `sowing_date` (Policy schedule) | Captures geographic fixed effects (Vidarbha vs. Marathwada rainshadow belts). |

---

## 2. Features Evaluated and Rejected Due to Temporal Data Leakage

To preserve strict actuarial integrity and technical defensibility during viva evaluation, the following features were explicitly evaluated and rejected:

| Candidate Feature | Why It Seemed Attractive | Reason for Rejection (Target / Future Leakage) |
| :--- | :--- | :--- |
| **In-Season Cumulative Monsoon Rainfall (July–August mm)** | Strongest direct correlation with crop drought stress. | **Severe Lookahead Leakage:** Rainfall during July–August occurs 30–75 days *after* policy inception ($t=0$). An underwriter or actuarial pricing engine does not know July rainfall when binding the contract in June. |
| **In-Season Dry Spell Length (consecutive rainless days)** | Highly predictive of mid-season adversity claims under PMFBY. | **Future Leakage:** Dry spells occur mid-season. Using them at $t=0$ leaks future weather realization into the baseline hazard. |
| **Peak In-Season ONI Anomaly (e.g., OND ONI)** | El Niño often peaks in October–December. | **Future Leakage:** The final peak intensity of an ENSO event is unobserved at June sowing. Using it leaks future Pacific warming. |
| **Mid-Season / Harvest NDVI (Satellite Vegetation Index)** | Directly measures biomass deficit from space. | **Severe Post-Inception Leakage:** Satellite imagery during crop development is an outcome metric, not an inception rating factor. |
| **State-Wide Post-Harvest Loss Ratio** | Strong signal of regional agricultural distress. | **Outcome Leakage:** Computed months after harvest from claims data; violates causality. |
| **Climatological 30-Year Normal including future years** | Standard offline practice in static meteorological tables. | **Climatological Lookahead:** Computing a 30-year normal across 1990–2020 when evaluating a 1995 policy incorporates 25 years of future climate data into the baseline. Our pipeline calculates normals strictly using $[y - 30, y - 1]$. |

---

## 3. ONI Index Provenance & Version Disclosure

- **Index Used**: NOAA Climate Prediction Center (CPC) **Legacy Oceanic Niño Index (ONI)**, derived from Extended Reconstructed Sea Surface Temperature version 5 (ERSST.v5) SST anomalies in the Niño 3.4 region ($5^\circ\text{N}–5^\circ\text{S}, 120^\circ–170^\circ\text{W}$).
- **Transition to RONI (February 2026)**: In February 2026, NOAA CPC transitioned operational ENSO monitoring to the **Relative Oceanic Niño Index (RONI)**, which subtracts global tropical mean SST anomalies to account for background greenhouse warming. AgriRisk AI uses the historical legacy ONI series (`data/raw/oni.txt`) calibrated with our 1990–2023 PMFBY simulation dataset, labeled explicitly in the user interface as **"ONI (legacy index, NOAA CPC)"**.
- **Sowing Season Windows (Assumptions)**:
  - **Kharif**: Sowing dates between **1 June and 31 October**.
  - **Rabi**: Sowing dates between **1 November and 31 March**.
  - **Off-season Window**: Sowing dates between **1 April and 31 May** fall outside both calibrated cropping windows and are rejected by the rating engine.
