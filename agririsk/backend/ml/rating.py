"""Premium computation, risk-tier assignment, and funding split.

Pure Python — no I/O, no model calls.
Inputs are model outputs (claim_prob_pct, relative hazard multiplier) + config constants.
Every output carries explicit labelled assumptions so callers can surface them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List, Optional

from backend.config import settings

# ── Baseline Crop Probabilities under Neutral Climate ─────────────────────────
# Model-calibrated reference probabilities under Neutral ENSO (ONI = 0.0, ΔRain = 0.0)
NEUTRAL_CROP_BASELINES: Dict[str, float] = {
    "Soybean": 9.60,
    "Cotton": 17.40,
    "Pigeon Pea": 16.80,
    "Jowar": 10.90,
    "Rice": 13.40,
    "Gram": 8.40,
    "Wheat": 7.50,
}


# ── Risk Tier ─────────────────────────────────────────────────────────────────


@dataclass
class RiskTier:
    tier: int  # 1 | 2 | 3
    label: str  # "Standard Cover" | "Elevated Cover" | "High Risk Cover"
    mandatory_advisory: bool  # True for Tier 2 and 3
    hazard_multiplier: float  # Relative climate hazard multiplier M_i = P_current / P_neutral


def assign_risk_tier(
    hazard_multiplier: Optional[float] = None,
    claim_prob_pct: Optional[float] = None,
) -> RiskTier:
    """Assign risk tier based on Relative Climate Hazard Multiplier (M_i).

    Rule: Cover is NEVER refused.
      - Tier 1: M_i < 1.15 (Standard Cover, advisory voluntary)
      - Tier 2: 1.15 <= M_i < 1.40 (Elevated Cover, mandatory advisory)
      - Tier 3: M_i >= 1.40 (High Risk Cover, mandatory advisory)

    If hazard_multiplier is not provided, falls back to legacy claim_prob_pct thresholds.
    """
    if hazard_multiplier is not None:
        mult = round(float(hazard_multiplier), 3)
        if mult >= settings.TIER_MULTIPLIER_HIGH:
            return RiskTier(
                tier=3,
                label="High Risk Cover",
                mandatory_advisory=True,
                hazard_multiplier=mult,
            )
        if mult >= settings.TIER_MULTIPLIER_ELEVATED:
            return RiskTier(
                tier=2,
                label="Elevated Cover",
                mandatory_advisory=True,
                hazard_multiplier=mult,
            )
        return RiskTier(
            tier=1,
            label="Standard Cover",
            mandatory_advisory=False,
            hazard_multiplier=mult,
        )

    # Fallback to legacy absolute claim probability if multiplier is omitted
    prob = claim_prob_pct if claim_prob_pct is not None else 10.0
    if prob >= settings.TIER3_THRESHOLD_PCT:
        return RiskTier(
            tier=3, label="High Risk Cover", mandatory_advisory=True, hazard_multiplier=1.5
        )
    if prob >= settings.TIER2_THRESHOLD_PCT:
        return RiskTier(
            tier=2, label="Elevated Cover", mandatory_advisory=True, hazard_multiplier=1.2
        )
    return RiskTier(tier=1, label="Standard Cover", mandatory_advisory=False, hazard_multiplier=1.0)


# ── Premium ───────────────────────────────────────────────────────────────────


@dataclass
class PremiumBreakdown:
    claim_prob_pct: float
    expected_loss_inr: float
    expected_loss_lakh: float
    gross_premium_inr: float
    premium_lakh: float
    # labelled assumptions
    loss_severity_pct: float
    loading_factor: float


def compute_premium(
    claim_prob_pct: float,
    sum_insured_inr: Optional[float] = None,
    sum_insured_lakh: Optional[float] = None,
    loss_severity_pct: Optional[float] = None,
    loading_factor: Optional[float] = None,
) -> PremiumBreakdown:
    """Compute premium from model claim probability.

    Formula:
        expected_loss = claim_prob × sum_insured × loss_severity_pct / 100
        premium       = expected_loss × (1 + loading_factor)

    Both severity and loading are labelled assumptions, never hidden.
    """
    sev = loss_severity_pct if loss_severity_pct is not None else settings.LOSS_SEVERITY_PCT
    load = loading_factor if loading_factor is not None else settings.PREMIUM_LOADING_FACTOR

    if sum_insured_inr is not None:
        si_inr = float(sum_insured_inr)
        si_lakh = si_inr / 100000.0
    elif sum_insured_lakh is not None:
        si_lakh = float(sum_insured_lakh)
        si_inr = si_lakh * 100000.0
    else:
        si_inr = 100000.0
        si_lakh = 1.0

    p_frac = claim_prob_pct / 100.0
    sev_frac = sev / 100.0

    expected_loss_inr = round(p_frac * si_inr * sev_frac, 2)
    gross_premium_inr = round(expected_loss_inr * (1.0 + load), 2)

    return PremiumBreakdown(
        claim_prob_pct=round(claim_prob_pct, 4),
        expected_loss_inr=expected_loss_inr,
        expected_loss_lakh=round(expected_loss_inr / 100000.0, 6),
        gross_premium_inr=gross_premium_inr,
        premium_lakh=round(gross_premium_inr / 100000.0, 6),
        loss_severity_pct=sev,
        loading_factor=load,
    )


# ── Funding Split ─────────────────────────────────────────────────────────────


@dataclass
class FundingSplit:
    total_premium_inr: float
    govt_inr: float
    csr_inr: float
    farmer_inr: float
    # in Lakh INR for macro reporting
    total_premium_lakh: float
    govt_lakh: float
    csr_lakh: float
    farmer_lakh: float
    # percentage shares
    govt_pct: float
    csr_pct: float
    farmer_pct: float
    farmer_capped: bool
    farmer_share_of_sum_insured_pct: float
    # mandatory disclosures
    csr_note: str = "Hypothetical CSR sponsor contribution — not PMFBY"
    model_note: str = "Proposed funding model — not PMFBY. Shares are configurable."


def compute_funding_split(
    premium: float | Decimal,
    area_acres: float = 1.0,
    cap_per_acre_inr: Optional[float] = None,
    total_sum_insured_inr: Optional[float] = None,
    is_lakh: bool = False,
) -> FundingSplit:
    """Compute government / CSR / farmer funding split with exact paisa rounding.

    Paisa Rounding Residual Rule:
      1. CSR share is quantized to nearest paisa using ROUND_HALF_UP.
      2. Farmer share is quantized to nearest paisa, capped at (area_acres * cap_per_acre).
      3. Government share is the EXACT RESIDUAL:
         Govt = Gross Premium - CSR - Farmer
      This guarantees Govt + CSR + Farmer == Gross Premium down to the exact paisa.
    """
    if is_lakh:
        prem_inr_float = float(premium) * 100000.0
    else:
        prem_inr_float = float(premium)

    gross_dec = Decimal(str(round(prem_inr_float, 2))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    govt_nominal_pct = Decimal(str(settings.FUNDING_GOVT_PCT))
    csr_nominal_pct = Decimal(str(settings.FUNDING_CSR_PCT))
    farmer_nominal_pct = Decimal("100.0") - govt_nominal_pct - csr_nominal_pct

    cap_rate = (
        cap_per_acre_inr if cap_per_acre_inr is not None else settings.FARMER_CAP_PER_ACRE_INR
    )
    cap_total_dec = (
        Decimal(str(round(area_acres, 4))) * Decimal(str(round(cap_rate, 2)))
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    csr_dec = (gross_dec * csr_nominal_pct / Decimal("100.0")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    farmer_raw_dec = (gross_dec * farmer_nominal_pct / Decimal("100.0")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    capped = farmer_raw_dec > cap_total_dec
    farmer_dec = min(farmer_raw_dec, cap_total_dec)

    # Government absorbs residual: eliminates any paisa rounding discrepancy
    govt_dec = gross_dec - csr_dec - farmer_dec

    assert govt_dec + csr_dec + farmer_dec == gross_dec, "Shares must sum to gross premium!"

    gross_f = float(gross_dec)
    govt_f = float(govt_dec)
    csr_f = float(csr_dec)
    farmer_f = float(farmer_dec)

    # Actual share percentages
    if gross_f > 0:
        g_pct = round((govt_f / gross_f) * 100.0, 3)
        c_pct = round((csr_f / gross_f) * 100.0, 3)
        f_pct = round((farmer_f / gross_f) * 100.0, 3)
    else:
        g_pct, c_pct, f_pct = 65.0, 30.0, 5.0

    # Farmer payment as % of Sum Insured
    if total_sum_insured_inr and total_sum_insured_inr > 0:
        farmer_si_pct = round((farmer_f / total_sum_insured_inr) * 100.0, 4)
    else:
        farmer_si_pct = 0.33

    return FundingSplit(
        total_premium_inr=gross_f,
        govt_inr=govt_f,
        csr_inr=csr_f,
        farmer_inr=farmer_f,
        total_premium_lakh=round(gross_f / 100000.0, 6),
        govt_lakh=round(govt_f / 100000.0, 6),
        csr_lakh=round(csr_f / 100000.0, 6),
        farmer_lakh=round(farmer_f / 100000.0, 6),
        govt_pct=g_pct,
        csr_pct=c_pct,
        farmer_pct=f_pct,
        farmer_capped=capped,
        farmer_share_of_sum_insured_pct=farmer_si_pct,
    )


# ── Instalment Schedule ───────────────────────────────────────────────────────


@dataclass
class InstalmentRow:
    instalment_no: int
    amount_inr: float
    amount_lakh: float
    due_month: str
    principal_inr: float
    interest_inr: float
    closing_balance_inr: float
    status: str = "Due Day 30"


def compute_instalment_schedule(
    farmer_premium: float,
    n: Optional[int] = None,
    annual_rate_pct: Optional[float] = None,
    start_day: int = 30,
    is_lakh: bool = False,
) -> List[InstalmentRow]:
    """Compute premium financing instalment schedule with standard amortisation.

    Uses standard monthly annuity amortisation:
        r = (annual_rate_pct / 100) / 12
        A = P * [r / (1 - (1 + r)^(-n))]

    This is PREMIUM FINANCING at a capped annual rate — it is NOT insurance interest.
    Unpaid instalments at claim trigger time are deducted from settlement without cancelling cover.
    """
    if is_lakh:
        p_inr = round(float(farmer_premium) * 100000.0, 2)
    else:
        p_inr = round(float(farmer_premium), 2)

    n_inst = n if n is not None and n > 0 else settings.INSTALMENT_N
    raw_rate = (
        annual_rate_pct if annual_rate_pct is not None else settings.INSTALMENT_RATE_DEFAULT_PCT
    )
    # Rate cannot exceed statutory cap
    rate = min(float(raw_rate), settings.INSTALMENT_RATE_CAP_PCT)

    if p_inr <= 0.0 or n_inst <= 0:
        return []

    schedule: List[InstalmentRow] = []

    if n_inst == 1 or rate <= 0.0:
        # Zero interest or single payment
        base_inst = round(p_inr / n_inst, 2)
        bal = p_inr
        for i in range(1, n_inst + 1):
            day_due = start_day + (i - 1) * 30
            p_val = bal if i == n_inst else base_inst
            bal = round(bal - p_val, 2)
            schedule.append(
                InstalmentRow(
                    instalment_no=i,
                    amount_inr=p_val,
                    amount_lakh=round(p_val / 100000.0, 6),
                    due_month=f"Month {i}",
                    principal_inr=p_val,
                    interest_inr=0.0,
                    closing_balance_inr=max(0.0, bal),
                    status=f"Due Day {day_due}",
                )
            )
        return schedule

    # Standard monthly amortisation
    r = (rate / 100.0) / 12.0
    annuity_factor = r / (1.0 - math.pow(1.0 + r, -n_inst))
    payment = round(p_inr * annuity_factor, 2)

    balance = p_inr
    for i in range(1, n_inst + 1):
        day_due = start_day + (i - 1) * 30
        interest = round(balance * r, 2)
        if i == n_inst:
            # Final instalment clears exact residual balance
            principal = balance
            actual_payment = round(principal + interest, 2)
            balance = 0.0
        else:
            principal = round(payment - interest, 2)
            actual_payment = payment
            balance = round(balance - principal, 2)

        schedule.append(
            InstalmentRow(
                instalment_no=i,
                amount_inr=actual_payment,
                amount_lakh=round(actual_payment / 100000.0, 6),
                due_month=f"Month {i}",
                principal_inr=principal,
                interest_inr=interest,
                closing_balance_inr=max(0.0, balance),
                status=f"Due Day {day_due}",
            )
        )

    return schedule
