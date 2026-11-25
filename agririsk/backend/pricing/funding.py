"""Funding split algorithm for AgriRisk AI.

Pure functions implementing the multi-scheme co-financing architecture across
Government (Centre + State), Private (sponsor), and Farmer shares. Uses Decimal
arithmetic for exact paisa allocation and zero rounding drift.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional, Union

from backend.pricing.config import FARMER_MIN_SHARE_PERCENT, pricing_config
from backend.pricing.normalize import normalize_crop, normalize_season


@dataclass(frozen=True)
class FundingSplitResult:
    """Exact paisa funding allocation among Government, Private, and Farmer."""

    total_premium_inr: Decimal
    gov_inr: Decimal
    private_inr: Decimal
    farmer_inr: Decimal
    gov_pct: Decimal
    private_pct: Decimal
    farmer_pct: Decimal
    raw_total_pct: Decimal
    adjusted: bool
    cap_applied: bool
    explanation: str

    # Cap top-up and policy switch fields
    cap_topup_inr: Decimal = Decimal("0.00")
    cap_topup_pct: Decimal = Decimal("0.00")
    cap_enabled: bool = False
    minimum_share_applied: bool = False

    # PMFBY specific breakdowns
    centre_inr: Optional[Decimal] = None
    state_inr: Optional[Decimal] = None
    centre_pct: Optional[Decimal] = None
    state_pct: Optional[Decimal] = None
    private_unused_inr: Optional[Decimal] = None
    centre_cap_binds: bool = False
    rule_applied: Optional[str] = None

    # Backward compatibility properties for existing modules
    @property
    def sponsor_inr(self) -> Decimal:
        return self.private_inr

    @property
    def sponsor_pct(self) -> Decimal:
        return self.private_pct

    @property
    def government_cap_topup_inr(self) -> Decimal:
        return self.cap_topup_inr

    @property
    def government_cap_topup_pct(self) -> Decimal:
        return self.cap_topup_pct


def split_funding_pmfby(
    premium: Union[Decimal, float, int],
    sum_insured_inr: Union[Decimal, float, int],
    crop: str,
    season: str,
    irrigated_fraction: float = 0.20,
    private_share_pct: Union[Decimal, float, int] = Decimal("0.0"),
) -> FundingSplitResult:
    """Calculate PMFBY guideline co-financing split.

    Formulation:
      1. Farmer Guideline Rate:
         - 5.0% for Cotton (commercial/annual horticultural)
         - 2.0% for Kharif foodgrains/oilseeds (Soybean, Pigeon Pea, Jowar, Rice)
         - 1.5% for Rabi foodgrains/oilseeds (Gram, Wheat, Jowar)
      2. PMFBY Farmer Statutory Payable = min(Rate * Sum Insured, Premium).
      3. Total Subsidy = Premium - PMFBY Farmer Statutory Payable.
      4. Centre Premium Rate Cap:
         - 25% for Irrigated holdings (irrigated_fraction >= 0.50)
         - 30% for Un-irrigated holdings (irrigated_fraction < 0.50)
         - Capped Premium = min(Premium, Cap Rate * Sum Insured)
         - Capped Subsidy = max(0, Capped Premium - PMFBY Farmer Statutory Payable)
         - Centre Share = 50% of Capped Subsidy
         - State Share = Total Subsidy - Centre Share (absorbs 100% of excess over cap).
      5. Private Contribution:
         - private_inr = min(private_share_pct * Premium, PMFBY Farmer Statutory Payable)
         - Any excess private share is unused (not charged to anyone).
         - Farmer Net Payable = PMFBY Farmer Statutory Payable - private_inr.
         - Centre and State shares are strictly unchanged.
      6. Rounding:
         - Farmer and private shares computed to the paisa first.
         - Centre share rounded to the paisa.
         - State share is the exact residual so all shares sum to premium to the paisa.
      7. Cap and configured minimum floor do NOT apply to PMFBY.
    """
    prem_dec = Decimal(str(premium)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    si_dec = Decimal(str(sum_insured_inr)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if prem_dec < Decimal("0.00") or si_dec <= Decimal("0.00"):
        raise ValueError("Premium and Sum Insured must be positive.")

    c_norm = normalize_crop(crop)
    s_norm = normalize_season(season)

    # 1. Farmer guideline rate
    if c_norm == "Cotton":
        farmer_rate = Decimal("0.05")
        rate_label = "5.0% (commercial)"
    elif s_norm == "Rabi":
        farmer_rate = Decimal("0.015")
        rate_label = "1.5% (Rabi foodgrains/oilseeds)"
    else:
        farmer_rate = Decimal("0.02")
        rate_label = "2.0% (Kharif foodgrains/oilseeds)"

    farmer_statutory = min(
        (si_dec * farmer_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        prem_dec,
    )
    total_subsidy = max(Decimal("0.00"), prem_dec - farmer_statutory)

    # 2. Centre Premium Rate Cap
    is_irrigated = float(irrigated_fraction) >= 0.50
    cap_rate = Decimal("0.25") if is_irrigated else Decimal("0.30")
    cap_premium = min(
        prem_dec, (cap_rate * si_dec).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )
    capped_subsidy = max(Decimal("0.00"), cap_premium - farmer_statutory)
    centre_cap_binds = prem_dec > (cap_rate * si_dec)

    centre_inr = (Decimal("0.50") * capped_subsidy).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    # 3. Private contribution offset against farmer share
    priv_pct_dec = Decimal(str(private_share_pct)).quantize(Decimal("0.1"))
    if priv_pct_dec > Decimal("0.0"):
        nominal_priv = (prem_dec * priv_pct_dec / Decimal("100.00")).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        priv_inr = min(nominal_priv, farmer_statutory)
        priv_unused = max(Decimal("0.00"), nominal_priv - priv_inr)
    else:
        priv_inr = Decimal("0.00")
        priv_unused = Decimal("0.00")

    # 4. Farmer net payable
    farmer_net_inr = max(Decimal("0.00"), farmer_statutory - priv_inr)

    # 5. State share is exact residual so Centre + State + Private + Farmer == Premium exactly
    state_inr = prem_dec - centre_inr - priv_inr - farmer_net_inr
    gov_inr = centre_inr + state_inr

    # Percentages
    gov_pct = ((gov_inr / prem_dec) * Decimal("100.00")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    centre_pct = ((centre_inr / prem_dec) * Decimal("100.00")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    state_pct = (gov_pct - centre_pct).quantize(Decimal("0.01"))
    priv_pct = ((priv_inr / prem_dec) * Decimal("100.00")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    farmer_pct = Decimal("100.00") - gov_pct - priv_pct

    explanation = (
        f"PMFBY guideline rules applied ({rate_label}). Total subsidy ₹{total_subsidy:,.2f} "
        f"shared between Centre (₹{centre_inr:,.2f}) and State (₹{state_inr:,.2f})."
    )
    if centre_cap_binds:
        explanation += (
            f" Centre share capped at {cap_rate * 100:.0f}% premium rate ceiling; "
            "State absorbs excess subsidy."
        )
    if priv_inr > Decimal("0.00"):
        explanation += (
            f" Private co-financing covered ₹{priv_inr:,.2f} of the farmer guideline share."
        )
        if priv_unused > Decimal("0.00"):
            explanation += f" (₹{priv_unused:,.2f} of nominal private pledge was unused)."

    return FundingSplitResult(
        total_premium_inr=prem_dec,
        gov_inr=gov_inr,
        private_inr=priv_inr,
        farmer_inr=farmer_net_inr,
        gov_pct=gov_pct,
        private_pct=priv_pct,
        farmer_pct=farmer_pct,
        raw_total_pct=Decimal("100.0"),
        adjusted=False,
        cap_applied=False,
        explanation=explanation,
        centre_inr=centre_inr,
        state_inr=state_inr,
        centre_pct=centre_pct,
        state_pct=state_pct,
        private_unused_inr=priv_unused,
        centre_cap_binds=centre_cap_binds,
        rule_applied="PMFBY",
    )


def split_funding(
    premium: Union[Decimal, float, int],
    gov_share_pct: Union[Decimal, float, int] = Decimal("0.0"),
    private_share_pct: Union[Decimal, float, int] = Decimal("0.0"),
    farmer_cap_inr: Optional[Union[Decimal, float, int]] = None,
    area_acres: Optional[float] = None,
    farmer_cap_per_acre: float = pricing_config.farmer_cap_per_acre_inr,
    farmer_cap_enabled: Optional[bool] = None,
    rule_scheme: Optional[str] = None,
    sum_insured_inr: Optional[Union[Decimal, float, int]] = None,
    crop: Optional[str] = None,
    season: Optional[str] = None,
    irrigated_fraction: float = 0.20,
) -> FundingSplitResult:
    """Calculate funding allocation for proposed models or official rule schemes."""
    if rule_scheme == "PMFBY":
        if sum_insured_inr is None or not crop or not season:
            raise ValueError("PMFBY calculation requires sum_insured_inr, crop, and season.")
        return split_funding_pmfby(
            premium=premium,
            sum_insured_inr=sum_insured_inr,
            crop=crop,
            season=season,
            irrigated_fraction=irrigated_fraction,
            private_share_pct=private_share_pct,
        )

    prem_dec = Decimal(str(premium)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if prem_dec < Decimal("0.00"):
        raise ValueError(f"Premium must be non-negative, got {premium}")

    gov_raw = Decimal(str(gov_share_pct)).quantize(Decimal("0.1"))
    priv_raw = Decimal(str(private_share_pct)).quantize(Decimal("0.1"))

    if gov_raw < Decimal("0.0") or priv_raw < Decimal("0.0"):
        raise ValueError("Scheme shares must be non-negative")

    s_total = (gov_raw + priv_raw).quantize(Decimal("0.1"))
    min_farmer = Decimal(str(FARMER_MIN_SHARE_PERCENT)).quantize(Decimal("0.1"))
    max_subsidy = (Decimal("100.0") - min_farmer).quantize(Decimal("0.1"))

    if farmer_cap_enabled is None:
        farmer_cap_enabled = pricing_config.farmer_cap_enabled

    adjusted = False
    minimum_share_applied = False
    explanation_parts = []

    # Case 1: No schemes selected
    if s_total == Decimal("0.0"):
        gov_pct = Decimal("0.00")
        priv_pct = Decimal("0.00")
        farmer_pct = Decimal("100.00")
        adjusted = False
        minimum_share_applied = False
        explanation_parts.append("No co-financing schemes selected.")

    # Case 2: S <= 100.0%
    elif s_total <= Decimal("100.0"):
        gov_pct = gov_raw.quantize(Decimal("0.01"))
        priv_pct = priv_raw.quantize(Decimal("0.01"))
        farmer_pct = (Decimal("100.00") - gov_pct - priv_pct).quantize(Decimal("0.01"))
        adjusted = False
        minimum_share_applied = False
        if farmer_pct == Decimal("0.00"):
            explanation_parts.append(
                "Scheme contributions cover 100% of the premium. No farmer payment due."
            )
        else:
            explanation_parts.append("Scheme contributions accepted without scaling adjustment.")

    # Case 3: S > 100.0%
    else:
        adjusted = True
        minimum_share_applied = True
        farmer_pct = min_farmer.quantize(Decimal("0.01"))

        # Pro-rata scaling to exactly max_subsidy
        scale = max_subsidy / s_total
        gov_pct = (gov_raw * scale).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        priv_pct = (max_subsidy - gov_pct).quantize(Decimal("0.01"))
        explanation_parts.append(
            f"Scheme contributions (raw total {s_total}%) were adjusted to fit "
            f"{max_subsidy}% subsidy pool."
        )

    # Initial Rupee calculation to exact paise
    gov_inr = (prem_dec * gov_pct / Decimal("100.00")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    priv_inr = (prem_dec * priv_pct / Decimal("100.00")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    farmer_inr_initial = prem_dec - gov_inr - priv_inr

    # Effective cap evaluation (only when farmer_cap_enabled is True)
    cap_applied = False
    cap_topup_inr = Decimal("0.00")
    cap_topup_pct = Decimal("0.00")

    effective_cap: Optional[Decimal] = None
    if farmer_cap_enabled:
        if farmer_cap_inr is not None:
            effective_cap = Decimal(str(farmer_cap_inr)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        elif area_acres is not None and area_acres > 0:
            effective_cap = (Decimal(str(area_acres)) * Decimal(str(farmer_cap_per_acre))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )

        if effective_cap is not None and farmer_inr_initial > effective_cap:
            cap_applied = True
            farmer_inr = effective_cap
            cap_topup_inr = farmer_inr_initial - effective_cap
            if prem_dec > Decimal("0.00"):
                cap_topup_pct = ((cap_topup_inr / prem_dec) * Decimal("100.00")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                farmer_pct = Decimal("100.00") - gov_pct - priv_pct - cap_topup_pct
            else:
                farmer_pct = Decimal("0.00")
            explanation_parts.append(
                f"Farmer contribution capped at ₹{effective_cap:,.2f}; "
                f"Government top-up (per-acre cap) covers excess of ₹{cap_topup_inr:,.2f}."
            )
        else:
            farmer_inr = farmer_inr_initial
    else:
        farmer_inr = farmer_inr_initial

    return FundingSplitResult(
        total_premium_inr=prem_dec,
        gov_inr=gov_inr,
        private_inr=priv_inr,
        farmer_inr=farmer_inr,
        gov_pct=gov_pct,
        private_pct=priv_pct,
        farmer_pct=farmer_pct,
        raw_total_pct=s_total,
        adjusted=adjusted,
        cap_applied=cap_applied,
        explanation=" ".join(explanation_parts),
        cap_topup_inr=cap_topup_inr,
        cap_topup_pct=cap_topup_pct,
        cap_enabled=bool(farmer_cap_enabled),
        minimum_share_applied=minimum_share_applied,
    )


def split(
    premium: Union[Decimal, float, int],
    gov_share: Union[Decimal, float, int] = pricing_config.funding_gov_default_pct,
    sponsor_share: Union[Decimal, float, int] = pricing_config.funding_private_default_pct,
    farmer_cap: Union[Decimal, float, int, None] = None,
) -> FundingSplitResult:
    """Legacy tripartite interface validating statutory default ranges."""
    gov_f = float(gov_share)
    spon_f = float(sponsor_share)

    if gov_f < 60.0 or gov_f > 70.0:
        raise ValueError(f"Government share must be between 60% and 70%, got {gov_f}%")
    if spon_f < 25.0 or spon_f > 35.0:
        raise ValueError(f"Sponsor share must be between 25% and 35%, got {spon_f}%")
    if gov_f + spon_f > 100.0:
        raise ValueError(f"Combined subsidy exceeds 100%, got {gov_f + spon_f}%")

    res = split_funding(
        premium=premium,
        gov_share_pct=gov_share,
        private_share_pct=sponsor_share,
        farmer_cap_inr=farmer_cap,
        farmer_cap_enabled=True if farmer_cap is not None else False,
    )

    if res.cap_applied and farmer_cap is not None:
        cap_val = float(farmer_cap)
        excess = float(res.cap_topup_inr)
        legacy_explanation = (
            f"Farmer contribution capped at INR {cap_val:,.2f}; "
            f"excess of INR {excess:,.2f} absorbed by government."
        )
        return replace(res, explanation=legacy_explanation)

    return res
