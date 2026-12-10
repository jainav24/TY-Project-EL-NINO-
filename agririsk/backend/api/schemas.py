"""Pydantic v2 schemas and OpenAPI specifications for AgriRisk AI endpoints."""

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class BaseResponseModel(BaseModel):
    data_source: str = Field(
        default="synthetic",
        description="Data provenance indicator. PMFBY claim records are simulated/synthetic.",
    )
    model_version: str = Field(
        default="0.1.0",
        description="Version of the underlying Cox-PH survival rating model.",
    )


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[Any] = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


# 1. /portfolio/risk
class DistrictHazardRank(BaseModel):
    rank: int
    district: str
    hazard_multiplier: float
    baseline_expected_claims: float
    current_enso_expected_claims: float
    pct_claim_increase: float
    total_insured_units: int
    total_sum_insured_lakh: float


class PortfolioSurvivalPoint(BaseModel):
    day: int
    neutral: float
    moderate: float
    strong: float


class CropBenchmarkItem(BaseModel):
    name: str
    season_days: int
    neutral_risk_pct: float
    moderate_risk_pct: float
    strong_risk_pct: float
    surge_pct: float


class PortfolioRiskResponse(BaseResponseModel):
    state: str
    season: str
    current_enso_phase: str
    current_oni_anomaly: float
    oni_period: Optional[str] = None
    total_portfolio_units: int
    total_sum_insured_crore: float
    total_baseline_claims: float
    total_current_claims: float
    overall_claim_surge_pct: float
    district_rankings: List[DistrictHazardRank]
    survival_curves: List[PortfolioSurvivalPoint] = []
    crop_benchmarks: List[CropBenchmarkItem] = []


# 2. /what-if
class WhatIfRequest(BaseModel):
    district: str = Field(
        ...,
        description="Pilot district in Maharashtra (e.g., 'Akola', 'Beed', 'Nagpur')",
        json_schema_extra={"example": "Akola"},
    )
    crop: str = Field(
        ...,
        description="Crop variety (e.g., 'Soybean', 'Cotton', 'Jowar', 'Gram', 'Wheat')",
        json_schema_extra={"example": "Soybean"},
    )
    scenario: Literal["neutral", "moderate", "strong"] = Field(
        ...,
        description="Climate scenario: neutral, moderate (El Nino ~ +1.0 C), or strong (+2.0 C)",
        json_schema_extra={"example": "moderate"},
    )
    portfolio_size: int = Field(
        ...,
        ge=1,
        le=50000,
        description="Number of insured crop-season notified units in the portfolio",
        json_schema_extra={"example": 100},
    )
    sum_insured_inr: float = Field(
        ...,
        gt=0,
        description="Total sum insured in Indian Rupees (INR)",
        json_schema_extra={"example": 45000000.0},
    )


class TimelineSurvivalPoint(BaseModel):
    time_days: int
    survival_prob: float
    cumulative_incidence: float
    ci_lower: float
    ci_upper: float


class TemporalWindowPayout(BaseModel):
    window_days: str
    start_day: int
    end_day: int
    expected_claims: float
    expected_payout_lakh: float
    expected_payout_crore: float


class ReserveEstimateBand(BaseModel):
    point_estimate_lakh: float
    point_estimate_crore: float
    ci_80_lower_lakh: float
    ci_80_upper_lakh: float
    ci_80_lower_crore: float
    ci_80_upper_crore: float


class WhatIfResponse(BaseResponseModel):
    district: str
    crop: str
    season: str
    scenario_applied: str
    scenario_parameters: Dict[str, Any]
    assumptions_used: Dict[str, Any]
    expected_claims: Dict[str, float]
    reserve_requirement: ReserveEstimateBand
    naive_baseline_comparison: Dict[str, Any]
    temporal_windows: List[TemporalWindowPayout]
    representative_survival_curve: List[TimelineSurvivalPoint]


# 3. /advisory/{district}/{crop}
class AdvisoryRecommendationItem(BaseModel):
    text: str
    source: str = "source needed"


class FarmerAdvisoryResponse(BaseResponseModel):
    district: str
    crop: str
    season: str
    current_enso_phase: str
    current_oni_anomaly: float
    climate_hazard_level: Literal["Low", "Moderate", "Elevated", "Severe"]
    estimated_crop_failure_risk_pct: float
    critical_vulnerability_window_days: str
    agronomic_recommendations: List[str]
    recommendation_details: Optional[List[AdvisoryRecommendationItem]] = None
    advisory_notice: str


# 4. /chat
class ChatRequest(BaseModel):
    query: str = Field(
        ...,
        description="User question about risk metrics, climate scenarios, crop advisory, or quote",
        json_schema_extra={"example": "Why did my reserve increase under Moderate El Nino?"},
    )
    audience: Literal["insurer", "farmer"] = Field(
        default="insurer",
        description="Audience: 'insurer' (actuarial) or 'farmer' (agronomic)",
        json_schema_extra={"example": "insurer"},
    )
    context_type: Literal["what_if", "advisory", "portfolio", "quote"] = Field(
        ...,
        description="Context module to ground the explanation",
        json_schema_extra={"example": "what_if"},
    )
    context_params: Dict[str, Any] = Field(
        ...,
        description="Parameters to generate server-side verified context",
        json_schema_extra={
            "example": {
                "district": "Akola",
                "crop": "Soybean",
                "scenario": "moderate",
                "portfolio_size": 100,
                "sum_insured_inr": 45000000.0,
            }
        },
    )


class ChatResponse(BaseResponseModel):
    reply: str
    explanation_source: Literal["gemini", "template_fallback"]
    audience: str
    verified_context_numbers: List[float]
    disclaimer: str


# 5. /model/card
class ModelCardResponse(BaseResponseModel):
    model_type: str
    specification: str
    training_data_summary: Dict[str, Any]
    hazard_ratios: List[Dict[str, Any]]
    validation_metrics: Dict[str, Any]
    proportional_hazards_audit: Dict[str, Any]
    calibration_metrics: Dict[str, Any]
    known_limitations: List[str]
    rating_assumptions: Optional[Dict[str, Any]] = None


# 6. /quote
class QuoteRequest(BaseModel):
    district: str = Field(
        ..., json_schema_extra={"example": "Akola"}, description="Notified district (Maharashtra)"
    )
    crop: str = Field(..., json_schema_extra={"example": "Soybean"}, description="Crop variety")
    area_acres: Optional[float] = Field(
        5.0,
        ge=0.5,
        json_schema_extra={"example": 5.0},
        description="Total cultivated area in acres",
    )
    sum_insured_per_acre_inr: Optional[float] = Field(
        30000.0,
        ge=10000.0,
        le=100000.0,
        json_schema_extra={"example": 30000.0},
        description="Scale of finance sum insured per acre in INR",
    )
    sum_insured_lakh: Optional[float] = Field(
        None,
        gt=0,
        json_schema_extra={"example": 5.0},
        description="Optional total sum insured in Lakh INR",
    )
    financing_term_instalments: Optional[int] = Field(
        3,
        ge=1,
        le=12,
        json_schema_extra={"example": 3},
        description="Number of monthly instalments within season",
    )
    sowing_date: Optional[str] = Field(
        None, json_schema_extra={"example": "2024-06-20"}, description="Sowing date (YYYY-MM-DD)"
    )
    season: Optional[str] = Field(
        None, json_schema_extra={"example": "Kharif"}, description="Kharif or Rabi"
    )
    year: Optional[int] = Field(
        None, json_schema_extra={"example": 2024}, description="Sowing crop year"
    )
    irrigated_fraction: Optional[float] = Field(
        0.20, ge=0.0, le=1.0, description="Irrigated fraction"
    )
    government_scheme_id: Optional[str] = Field(
        None, description="Optional chosen government co-financing scheme ID"
    )
    private_scheme_id: Optional[str] = Field(
        None, description="Optional chosen private co-financing scheme ID"
    )


class FundingBreakdown(BaseModel):
    total_premium_inr: float
    govt_inr: float
    centre_inr: Optional[float] = None
    state_inr: Optional[float] = None
    private_inr: float = 0.0
    csr_inr: float = 0.0  # Backward compatibility
    farmer_inr: float
    total_premium_lakh: float
    govt_lakh: float
    centre_lakh: Optional[float] = None
    state_lakh: Optional[float] = None
    private_lakh: float = 0.0
    csr_lakh: float = 0.0  # Backward compatibility
    farmer_lakh: float
    govt_pct: float
    centre_pct: Optional[float] = None
    state_pct: Optional[float] = None
    private_pct: float = 0.0
    csr_pct: float = 0.0  # Backward compatibility
    farmer_pct: float
    raw_total_pct: float = 0.0
    adjusted: bool = False
    farmer_capped: bool
    farmer_share_of_sum_insured_pct: float
    cap_topup_inr: float = 0.0
    cap_topup_pct: float = 0.0
    cap_enabled: bool = False
    minimum_share_applied: bool = False
    government_scheme_id: Optional[str] = None
    private_scheme_id: Optional[str] = None
    government_scheme_name: Optional[str] = None
    private_scheme_name: Optional[str] = None
    private_contribution_used_inr: Optional[float] = None
    private_contribution_unused_inr: Optional[float] = None
    rule_applied: Optional[str] = None
    private_note: str = ""
    csr_note: str = ""
    model_note: str = ""


class SchemeItem(BaseModel):
    id: str
    name: str
    type: str  # "government" | "private"
    kind: Literal["rule", "fixed_share", "info"] = "fixed_share"
    origin: Literal["official", "proposed", "user_added", "reference", "built_in", "linked_real"] = "proposed"
    share_percent: Optional[float] = 0.0
    rule_type: Optional[str] = None
    parameterized: Optional[bool] = None
    disabled: bool = False
    note: Optional[str] = None
    eligible_crops: List[str] = Field(default_factory=list)
    eligible_seasons: List[str] = Field(default_factory=list)
    eligible_districts: List[str] = Field(default_factory=list)
    description: str = ""
    source: str = "illustrative, replace with sourced data"
    verified: bool = False
    share_basis: Optional[str] = None
    real_world_role: Optional[str] = None
    tag: Optional[str] = None
    disclaimer: Optional[str] = None


class ReferenceSchemeItem(BaseModel):
    id: str
    name: str
    kind: str = "info"
    origin: str = "reference"
    note: str
    source: str


class CreateSchemeRequest(BaseModel):
    name: str = Field(
        ...,
        min_length=3,
        max_length=60,
        description="Scheme display name (3-60 characters, plain text)",
    )
    type: Literal["government", "private"] = Field(
        ...,
        description="Type of scheme: government or private",
    )
    share_percent: float = Field(
        ...,
        gt=0.0,
        le=100.0,
        description="Premium subsidy share percentage (0.0 < share <= 100.0, 1 decimal place)",
    )
    description: Optional[str] = Field(
        None,
        max_length=140,
        description="Optional one-line plain language description (max 140 chars)",
    )
    eligible_crops: Optional[List[str]] = Field(
        default_factory=list,
        description="Optional eligible crops; empty or missing means all crops",
    )
    eligible_seasons: Optional[List[str]] = Field(
        default_factory=list,
        description="Optional eligible seasons; empty or missing means all seasons",
    )
    eligible_districts: Optional[List[str]] = Field(
        default_factory=list,
        description="Optional eligible districts; empty or missing means all districts",
    )


class DeleteSchemeResponse(BaseModel):
    message: str
    id: str


class SchemesCatalogResponse(BaseResponseModel):
    version: str = "2.0.0"
    official_rules: List[SchemeItem] = Field(default_factory=list)
    linked_programmes: List[SchemeItem] = Field(default_factory=list)
    government: List[SchemeItem]
    private: List[SchemeItem]
    reference_only: List[ReferenceSchemeItem] = Field(default_factory=list)
    pmfby_parameters: Optional[Dict[str, Any]] = None


class FundingQuoteRequest(BaseModel):
    quote_id: Optional[str] = None
    district: Optional[str] = None
    crop: Optional[str] = None
    area_acres: Optional[float] = None
    sum_insured_per_acre_inr: Optional[float] = None
    sowing_date: Optional[str] = None
    season: Optional[str] = None
    year: Optional[int] = None
    irrigated_fraction: Optional[float] = None
    financing_term_instalments: Optional[int] = 3
    government_scheme_id: Optional[str] = None
    private_scheme_id: Optional[str] = None
    # Client-sent shares strictly ignored
    government_share_percent: Optional[float] = None
    private_share_percent: Optional[float] = None


class SchemePayerInfo(BaseModel):
    scheme: Optional[str] = None
    percent: float
    paise: int


class CapTopupInfo(BaseModel):
    enabled: bool
    applied: bool
    percent: float
    paise: int


class FarmerPayerInfo(BaseModel):
    percent: float
    paise: int


class FundingQuoteResponse(BaseResponseModel):
    quote_id: Optional[str] = None
    total_premium_inr: float
    premium_paise: int
    government: SchemePayerInfo
    private: SchemePayerInfo
    cap_topup: CapTopupInfo
    farmer: FarmerPayerInfo
    raw_total_percent: float
    adjusted: bool
    minimum_share_applied: bool = False
    cap_enabled: bool = False
    farmer_cap_applied: bool = False

    # Retain existing fields for full backward compatibility
    government_scheme: Optional[SchemeItem] = None
    private_scheme: Optional[SchemeItem] = None
    shares_percent: Dict[str, float] = Field(default_factory=dict)
    shares_inr: Dict[str, float] = Field(default_factory=dict)
    centre_inr: Optional[float] = None
    state_inr: Optional[float] = None
    centre_pct: Optional[float] = None
    state_pct: Optional[float] = None
    private_contribution_used_inr: Optional[float] = None
    private_contribution_unused_inr: Optional[float] = None
    rule_applied: Optional[str] = None
    explanation: str = ""


class InstalmentItem(BaseModel):
    instalment_no: int
    amount_inr: float
    amount_lakh: float
    due_month: str
    principal_inr: float
    interest_inr: float
    closing_balance_inr: float
    status: str


class QuoteResponse(BaseResponseModel):
    quote_id: str
    district: str
    crop: str
    season: str
    year: int
    area_acres: float
    sowing_date: str
    sum_insured_per_acre_inr: float
    total_sum_insured_inr: float
    total_sum_insured_lakh: float
    sum_insured_lakh: float
    observed_oni_at_inception: float
    oni_period_note: str
    oni_value: Optional[float] = None
    oni_period: Optional[str] = None
    oni_period_months: Optional[str] = None
    oni_status: Optional[str] = "observed"
    latest_observed_oni: Optional[float] = None
    latest_observed_oni_period: Optional[str] = None
    model_oni_value: Optional[float] = None
    model_oni_period: Optional[str] = None
    enso_phase: str = "Neutral"
    is_backtest: bool = False
    backtest_label: Optional[str] = None
    quote_validity_days: int = 14
    claim_prob_pct: float
    claim_prob_parameter_uncertainty_interval: List[float]
    claim_prob_neutral: Optional[float] = None
    neutral_baseline_claim_prob_pct: float
    relative_risk_multiplier: float
    relative_hazard_multiplier: float
    risk_tier: int
    risk_tier_label: str
    mandatory_advisory: bool
    expected_loss_inr: float
    expected_loss_lakh: float
    gross_premium_inr: float
    premium_lakh: float
    funding: FundingBreakdown
    instalment_schedule: List[InstalmentItem]
    assumptions_used: Dict[str, Any]
    advisory_summary: Optional[str] = None
    area_level_notice: str = (
        "Risk evaluation is at notified area level (district x crop), not individual rating."
    )
    financing_disclosure: str = (
        "Premium financing at 4.0% p.a. default rate (statutory cap 10.0%). "
        "Unpaid instalments at claim time are deducted from settlement without cancelling coverage."
    )


# 7. /policies
class ApplicantPayload(BaseModel):
    name: str = Field(..., description="Full legal name of the applicant")
    email: str = Field(..., description="Unique email address")
    password: str = Field(..., description="Password (min 10 characters)")
    confirm_password: str = Field(..., description="Password confirmation")
    consent: bool = Field(..., description="Consent to demo terms")


class IssuePolicyRequest(BaseModel):
    quote_id: Optional[str] = Field(
        None,
        json_schema_extra={"example": "Q-A1B2C3"},
        description="Optional quote ID if referencing a previously calculated quote",
    )
    applicant: Optional[ApplicantPayload] = Field(
        None,
        description="Applicant registration details if not previously authenticated",
    )
    district: Optional[str] = Field(
        None, json_schema_extra={"example": "Akola"}, description="Notified district (Maharashtra)"
    )
    crop: Optional[str] = Field(
        None, json_schema_extra={"example": "Soybean"}, description="Crop variety"
    )
    area_acres: Optional[float] = Field(
        5.0,
        ge=0.5,
        json_schema_extra={"example": 5.0},
        description="Cultivated holding area in acres",
    )
    sum_insured_per_acre_inr: Optional[float] = Field(
        30000.0,
        ge=10000.0,
        le=100000.0,
        json_schema_extra={"example": 30000.0},
        description="Scale of finance sum insured per acre in INR",
    )
    sowing_date: Optional[str] = Field(
        None, json_schema_extra={"example": "2024-06-20"}, description="Sowing date (YYYY-MM-DD)"
    )
    season: Optional[str] = Field(
        None, json_schema_extra={"example": "Kharif"}, description="Kharif or Rabi"
    )
    year: Optional[int] = Field(None, json_schema_extra={"example": 2024}, description="Crop year")
    financing_term_instalments: Optional[int] = Field(
        3,
        ge=1,
        le=12,
        json_schema_extra={"example": 3},
        description="Number of monthly instalments",
    )
    irrigated_fraction: Optional[float] = Field(
        0.20, ge=0.0, le=1.0, description="Irrigated fraction"
    )
    government_scheme_id: Optional[str] = Field(
        None, description="Optional chosen government co-financing scheme ID"
    )
    private_scheme_id: Optional[str] = Field(
        None, description="Optional chosen private co-financing scheme ID"
    )
    # Scheme selections
    government_scheme_id: Optional[str] = Field(
        None, json_schema_extra={"example": "G1"}, description="Selected government scheme ID"
    )
    private_scheme_id: Optional[str] = Field(
        None, json_schema_extra={"example": "P1"}, description="Selected private scheme ID"
    )
    # Client may attempt to send client-side calculated numbers, which MUST be ignored:
    gross_premium_inr: Optional[float] = Field(
        None,
        description="Client-submitted premium (strictly ignored by server rating engine)",
    )
    farmer_premium_inr: Optional[float] = Field(
        None,
        description="Client-submitted farmer share (strictly ignored by server rating engine)",
    )
    government_share_percent: Optional[float] = Field(
        None,
        description="Client-submitted government % (strictly ignored by server rating engine)",
    )
    private_share_percent: Optional[float] = Field(
        None,
        description="Client-submitted private % (strictly ignored by server rating engine)",
    )


class SimulatedOutcomeResponse(BaseResponseModel):
    outcome_id: str = Field(..., json_schema_extra={"example": "OUT-4A5B6C7D"})
    policy_id: str = Field(..., json_schema_extra={"example": "POL-7F2A9B10"})
    event_triggered: bool = Field(..., json_schema_extra={"example": True})
    trigger_day_since_sowing: Optional[int] = Field(None, json_schema_extra={"example": 78})
    failure_stage: Optional[str] = Field(
        None, json_schema_extra={"example": "Flowering & Pod Formation"}
    )
    simulated_yield_loss_pct: float = Field(..., json_schema_extra={"example": 60.0})
    simulated_claim_inr: float = Field(..., json_schema_extra={"example": 90000.0})
    recorded_at: str = Field(..., json_schema_extra={"example": "2024-09-06T12:00:00Z"})
    dgp_version: str = Field("1.0.0", json_schema_extra={"example": "1.0.0"})


class PolicyRecord(BaseResponseModel):
    policy_id: str = Field(..., json_schema_extra={"example": "POL-7F2A9B10"})
    public_policy_id: Optional[str] = Field(None, json_schema_extra={"example": "AGR-2026-X9K4P2"})
    applicant_name: Optional[str] = None
    applicant_email: Optional[str] = None
    quote_id: str = Field(..., json_schema_extra={"example": "Q-A1B2C3"})
    district: str = Field(..., json_schema_extra={"example": "Akola"})
    crop: str = Field(..., json_schema_extra={"example": "Soybean"})
    season: str = Field(..., json_schema_extra={"example": "Kharif"})
    year: int = Field(..., json_schema_extra={"example": 2024})
    area_acres: float = Field(5.0, json_schema_extra={"example": 5.0})
    total_sum_insured_inr: float = Field(150000.0, json_schema_extra={"example": 150000.0})
    sum_insured_lakh: float = Field(1.5, json_schema_extra={"example": 1.5})
    gross_premium_inr: float = Field(14006.25, json_schema_extra={"example": 14006.25})
    premium_lakh: float = Field(0.140063, json_schema_extra={"example": 0.140063})
    farmer_premium_inr: float = Field(500.0, json_schema_extra={"example": 500.0})
    farmer_premium_lakh: float = Field(0.005, json_schema_extra={"example": 0.005})
    govt_premium_inr: float = Field(9304.37, json_schema_extra={"example": 9304.37})
    private_premium_inr: float = Field(4201.88, json_schema_extra={"example": 4201.88})
    csr_premium_inr: float = Field(4201.88, json_schema_extra={"example": 4201.88})
    government_scheme_id: Optional[str] = None
    private_scheme_id: Optional[str] = None
    raw_total_percent: Optional[float] = None
    adjusted_subsidy: bool = False
    government_scheme_snapshot: Optional[Dict[str, Any]] = None
    private_scheme_snapshot: Optional[Dict[str, Any]] = None
    risk_tier: int = Field(2, json_schema_extra={"example": 2})
    risk_tier_label: str = Field(
        "Tier 2: Elevated Cover", json_schema_extra={"example": "Tier 2: Elevated Cover"}
    )
    mandatory_advisory: bool = Field(True, json_schema_extra={"example": True})
    status: str = Field("Active", json_schema_extra={"example": "Active"})
    issued_at: str = Field(
        "2024-06-20T10:00:00Z", json_schema_extra={"example": "2024-06-20T10:00:00Z"}
    )
    created_at: Optional[str] = None
    area_level_notice: str = (
        "Area-level coverage for notified unit. Claim triggers modeled at district x crop level."
    )
    latest_outcome: Optional[SimulatedOutcomeResponse] = None


class SeasonSimulationResponse(BaseResponseModel):
    total_policies_simulated: int
    triggered_claims_count: int
    quoted_expected_claims: float
    total_simulated_claims_inr: float
    total_expected_loss_inr: float
    difference_explanation: str
    outcomes: List[SimulatedOutcomeResponse] = []


class RegisterSummaryResponse(BaseResponseModel):
    is_empty: bool
    total_portfolio_units: int
    total_sum_insured_inr: float
    total_sum_insured_crore: float
    total_gross_premium_inr: float
    total_gross_premium_crore: float
    funding: FundingBreakdown
    total_baseline_claims: float
    total_current_claims: float
    overall_claim_surge_pct: float
    reserve_requirement: ReserveEstimateBand
    naive_baseline_comparison: Dict[str, Any]
    temporal_windows: List[TemporalWindowPayout]
    district_rankings: List[DistrictHazardRank] = []


class PolicyDetailResponse(PolicyRecord):
    funding: Optional[FundingBreakdown] = None
    instalment_schedule: List[InstalmentItem] = []
    quote_details: Optional[Dict[str, Any]] = None
    simulated_outcomes: List[SimulatedOutcomeResponse] = []


# 10. /meta (Single Source of Truth metadata contract)
class SeasonWindowMeta(BaseModel):
    start_month: int
    start_day: int
    end_month: int
    end_day: int
    label: str


class SowingWindowLimitsMeta(BaseModel):
    max_days_ahead: int
    backtest_mode: bool
    max_oni_staleness_months: int
    max_oni_cache_staleness_months: int


class MinMaxRangeMeta(BaseModel):
    min: float
    max: float
    default: Optional[float] = None


class AssumptionsMeta(BaseModel):
    loss_severity_pct: float
    loading_pct: float
    parameter_uncertainty_band_pct: int
    farmer_cap_enabled: bool
    farmer_cap_per_acre_inr: float
    farmer_min_share_percent: float
    funding_gov_default_pct: float
    funding_private_default_pct: float
    instalment_rate_default_pct: float
    instalment_rate_cap_pct: float
    instalment_n_default: int
    naive_baseline_loss_ratio_pct: float
    vulnerability_window_days: str
    dgp_version: str
    dgp_shape_rho: float
    dgp_scale_lambda: float


class RiskTierMeta(BaseModel):
    tier: int
    code: str
    label: str
    short_label: str
    min_multiplier: Optional[float] = None
    max_multiplier: Optional[float] = None
    legacy_prob_cutoff_pct: Optional[float] = None
    description: str


class FinancingRateOptionMeta(BaseModel):
    rate_pct: float
    label: str


class ValidationLimitsMeta(BaseModel):
    area_acres: MinMaxRangeMeta
    sum_insured_per_acre_inr: MinMaxRangeMeta
    instalments: MinMaxRangeMeta
    interest_rate_pct: MinMaxRangeMeta
    custom_scheme_share_pct: MinMaxRangeMeta
    custom_scheme_name_len: MinMaxRangeMeta
    age: MinMaxRangeMeta
    password_len: MinMaxRangeMeta
    full_name_len: MinMaxRangeMeta
    land_ref_max_len: int
    no_land_record_value: str
    consent_version: str
    languages: List[str]
    genders: List[str]
    what_if_portfolio_size: MinMaxRangeMeta
    what_if_sum_insured_inr: MinMaxRangeMeta
    assistant_max_chars: int


class ClimateBannerMeta(BaseModel):
    latest_observed_oni: float
    latest_observed_oni_period: str
    latest_observed_oni_status: str
    current_enso_phase: str
    default_season_label: str
    enso_el_nino_threshold: float
    enso_la_nina_threshold: float
    oni_source_label: str


class ScenarioOptionMeta(BaseModel):
    key: str
    name: str
    label: str
    lagged_oni: float
    antecedent_rf_dev_pct: float
    description: str


class MetaResponse(BaseResponseModel):
    pilot_state: str
    districts: List[str]
    seasons: List[str]
    crops: List[str]
    crops_by_season: Dict[str, List[str]]
    crop_maturity_days: Dict[str, int]
    season_windows: Dict[str, SeasonWindowMeta]
    off_season_window_label: str
    sowing_window_limits: SowingWindowLimitsMeta
    quote_validity_days: int
    model_family: str
    training_period_label: str
    temporal_holdout_train_label: str
    temporal_holdout_test_label: str
    spatial_holdout_train_districts: int
    spatial_holdout_test_districts: int
    assumptions: AssumptionsMeta
    risk_tiers: List[RiskTierMeta]
    validation: ValidationLimitsMeta
    climate_banner: ClimateBannerMeta
    scenarios: List[ScenarioOptionMeta]
    financing_term_options: List[int]
    financing_rate_options: List[FinancingRateOptionMeta]
    statuses: List[str]
    helplines: Dict[str, str]
    demo_account_label: str
