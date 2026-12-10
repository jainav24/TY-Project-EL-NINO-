/**
 * Typed API Client for AgriRisk AI.
 * Proxies calls to /api/* via Vite dev proxy or relative path in production.
 */

export interface DistrictHazardRank {
  rank: number;
  district: string;
  hazard_multiplier: number;
  baseline_expected_claims: number;
  current_enso_expected_claims: number;
  pct_claim_increase: number;
  total_insured_units: number;
  total_sum_insured_lakh: number;
}

export interface PortfolioSurvivalPoint {
  day: number;
  neutral: number;
  moderate: number;
  strong: number;
}

export interface CropBenchmarkItem {
  name: string;
  season_days: number;
  neutral_risk_pct: number;
  moderate_risk_pct: number;
  strong_risk_pct: number;
  surge_pct: number;
}

export interface PortfolioRiskResponse {
  data_source: string;
  model_version: string;
  state: string;
  season: string;
  current_enso_phase: string;
  current_oni_anomaly: number;
  oni_period?: string;
  total_portfolio_units: number;
  total_sum_insured_crore: number;
  total_baseline_claims: number;
  total_current_claims: number;
  overall_claim_surge_pct: number;
  district_rankings: DistrictHazardRank[];
  survival_curves?: PortfolioSurvivalPoint[];
  crop_benchmarks?: CropBenchmarkItem[];
}

export interface TemporalWindowPayout {
  window_days: string;
  start_day: number;
  end_day: number;
  expected_claims: number;
  expected_payout_lakh: number;
  expected_payout_crore: number;
}

export interface TimelineSurvivalPoint {
  time_days: number;
  survival_prob: number;
  cumulative_incidence: number;
  ci_lower: number;
  ci_upper: number;
}

export interface WhatIfRequest {
  district: string;
  crop: string;
  scenario: 'neutral' | 'moderate' | 'strong';
  portfolio_size: number;
  sum_insured_inr: number;
}

export interface WhatIfResponse {
  data_source: string;
  model_version: string;
  district: string;
  crop: string;
  season: string;
  scenario_applied: string;
  scenario_parameters: {
    lagged_oni_anomaly: number;
    antecedent_rf_deviation_pct: number;
    description: string;
  };
  assumptions_used: {
    loss_severity_pct: number;
    sum_insured_unit: string;
    loss_severity_note: string;
    naive_baseline_loss_ratio_pct: number;
  };
  expected_claims: {
    point_estimate: number;
    claim_rate_pct: number;
    ci_80_lower: number;
    ci_80_upper: number;
  };
  reserve_requirement: {
    point_estimate_lakh: number;
    point_estimate_crore: number;
    ci_80_lower_lakh: number;
    ci_80_upper_lakh: number;
    ci_80_lower_crore: number;
    ci_80_upper_crore: number;
  };
  naive_baseline_comparison: {
    naive_baseline_reserve_lakh: number;
    naive_baseline_reserve_crore: number;
    reserve_gap_lakh: number;
    reserve_gap_crore: number;
    under_reserved_pct: number;
    verdict: string;
  };
  temporal_windows: TemporalWindowPayout[];
  representative_survival_curve: TimelineSurvivalPoint[];
}

export interface ModelCardResponse {
  data_source: string;
  model_version: string;
  model_type: string;
  specification: string;
  training_data_summary: {
    total_records: number;
    total_events: number;
    overall_event_rate: number;
    overall_censoring_rate: number;
    median_follow_up_days: number;
  };
  hazard_ratios: Array<{
    covariate: string;
    unit: string;
    coef: number;
    std_error: number;
    hazard_ratio: number;
    ci_95_lower: number;
    ci_95_upper: number;
    p_value: number;
  }>;
  validation_metrics: any;
  proportional_hazards_audit: any;
  calibration_metrics: any;
  known_limitations: string[];
  rating_assumptions?: any;
}

export interface QuoteRequest {
  district: string;
  crop: string;
  area_acres?: number;
  sum_insured_per_acre_inr?: number;
  sum_insured_lakh?: number;
  financing_term_instalments?: number;
  sowing_date?: string;
  season?: string;
  year?: number;
  irrigated_fraction?: number;
  government_scheme_id?: string;
  private_scheme_id?: string;
}

export interface FundingBreakdown {
  total_premium_inr: number;
  govt_inr: number;
  centre_inr?: number;
  state_inr?: number;
  private_inr?: number;
  csr_inr: number;
  farmer_inr: number;
  total_premium_lakh: number;
  govt_lakh: number;
  centre_lakh?: number;
  state_lakh?: number;
  private_lakh?: number;
  csr_lakh: number;
  farmer_lakh: number;
  govt_pct: number;
  centre_pct?: number;
  state_pct?: number;
  private_pct?: number;
  csr_pct: number;
  farmer_pct: number;
  raw_total_pct?: number;
  adjusted?: boolean;
  farmer_capped: boolean;
  cap_topup_inr?: number;
  cap_topup_pct?: number;
  cap_enabled?: boolean;
  farmer_share_of_sum_insured_pct: number;
  government_scheme_id?: string;
  private_scheme_id?: string;
  government_scheme_name?: string;
  private_scheme_name?: string;
  private_contribution_used_inr?: number;
  private_contribution_unused_inr?: number;
  rule_applied?: string;
  private_note?: string;
  csr_note: string;
  model_note: string;
}

export interface InstalmentItem {
  instalment_no: number;
  amount_inr: number;
  amount_lakh: number;
  due_month: string;
  principal_inr: number;
  interest_inr: number;
  closing_balance_inr: number;
  status: string;
}

export interface QuoteResponse {
  data_source: string;
  model_version: string;
  quote_id: string;
  district: string;
  crop: string;
  season: string;
  year: number;
  area_acres: number;
  sowing_date: string;
  sum_insured_per_acre_inr: number;
  total_sum_insured_inr: number;
  total_sum_insured_lakh: number;
  sum_insured_lakh: number;
  observed_oni_at_inception: number;
  oni_period_note: string;
  oni_value?: number;
  oni_period?: string;
  oni_period_months?: string;
  oni_status?: string;
  latest_observed_oni?: number;
  latest_observed_oni_period?: string;
  model_oni_value?: number;
  model_oni_period?: string;
  enso_phase?: string;
  is_backtest?: boolean;
  backtest_label?: string | null;
  quote_validity_days?: number;
  claim_prob_pct: number;
  claim_prob_parameter_uncertainty_interval: [number, number];
  claim_prob_neutral?: number;
  neutral_baseline_claim_prob_pct: number;
  relative_risk_multiplier?: number;
  relative_hazard_multiplier: number;
  risk_tier: number;
  risk_tier_label: string;
  mandatory_advisory: boolean;
  expected_loss_inr: number;
  expected_loss_lakh: number;
  gross_premium_inr: number;
  premium_lakh: number;
  loss_severity?: number;
  loading_factor?: number;
  funding: FundingBreakdown;
  instalment_schedule: InstalmentItem[];
  assumptions_used: Record<string, any>;
  advisory_summary?: string;
  area_level_notice: string;
  financing_disclosure: string;
}

export interface SimulatedOutcomeResponse {
  data_source: string;
  model_version: string;
  outcome_id: string;
  policy_id: string;
  event_triggered: boolean;
  trigger_day_since_sowing: number | null;
  failure_stage: string | null;
  simulated_yield_loss_pct: number;
  simulated_claim_inr: number;
  recorded_at: string;
  dgp_version: string;
}

export interface PolicyRecord {
  data_source: string;
  model_version: string;
  policy_id: string;
  public_policy_id?: string;
  applicant_name?: string;
  applicant_email?: string;
  quote_id: string;
  district: string;
  crop: string;
  season: string;
  year: number;
  area_acres?: number;
  total_sum_insured_inr?: number;
  sum_insured_lakh: number;
  gross_premium_inr?: number;
  premium_lakh: number;
  farmer_premium_inr?: number;
  farmer_premium_lakh: number;
  govt_premium_inr?: number;
  csr_premium_inr?: number;
  risk_tier: number;
  risk_tier_label: string;
  status: string;
  created_at: string;
  area_level_notice: string;
  latest_outcome?: SimulatedOutcomeResponse | null;
}

export interface PolicyDetailResponse extends PolicyRecord {
  funding?: FundingBreakdown | null;
  instalment_schedule: InstalmentItem[];
  quote_details?: Record<string, any> | null;
  simulated_outcomes: SimulatedOutcomeResponse[];
}

export interface SeasonSimulationResponse {
  data_source: string;
  model_version: string;
  total_policies_simulated: number;
  triggered_claims_count: number;
  quoted_expected_claims: number;
  total_simulated_claims_inr: number;
  total_expected_loss_inr: number;
  difference_explanation: string;
  outcomes: SimulatedOutcomeResponse[];
}

export interface RegisterSummaryResponse {
  data_source: string;
  model_version: string;
  is_empty: boolean;
  total_portfolio_units: number;
  total_sum_insured_inr: number;
  total_sum_insured_crore: number;
  total_gross_premium_inr: number;
  total_gross_premium_crore: number;
  funding: FundingBreakdown;
  total_baseline_claims: number;
  total_current_claims: number;
  overall_claim_surge_pct: number;
  reserve_requirement: {
    point_estimate_lakh: number;
    point_estimate_crore: number;
    ci_80_lower_lakh: number;
    ci_80_upper_lakh: number;
    ci_80_lower_crore: number;
    ci_80_upper_crore: number;
  };
  naive_baseline_comparison: {
    naive_baseline_rate_pct: number;
    naive_baseline_reserve_crore: number;
    reserve_gap_crore: number;
    under_reserved_pct: number;
  };
  temporal_windows: Array<{
    window_days: string;
    start_day: number;
    end_day: number;
    expected_claims: number;
    expected_payout_lakh: number;
    expected_payout_crore: number;
  }>;
  district_rankings: DistrictHazardRank[];
}

export interface FarmerAdvisoryResponse {
  data_source: string;
  model_version: string;
  district: string;
  crop: string;
  season: string;
  current_enso_phase: string;
  current_oni_anomaly: number;
  climate_hazard_level: 'Low' | 'Moderate' | 'Elevated' | 'Severe';
  estimated_crop_failure_risk_pct: number;
  critical_vulnerability_window_days: string;
  agronomic_recommendations: string[];
  recommendation_details?: Array<{ text: string; source: string }>;
  advisory_notice: string;
}

export interface ChatRequest {
  query: string;
  audience?: 'insurer' | 'farmer';
  context_type: 'what_if' | 'advisory' | 'portfolio' | 'quote';
  context_params: Record<string, any>;
}

export interface ChatResponse {
  data_source: string;
  model_version: string;
  reply: string;
  explanation_source: 'gemini' | 'template_fallback';
  audience: string;
  verified_context_numbers: number[];
  disclaimer: string;
}

const API_BASE = '/api';

export async function postChat(payload: ChatRequest): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: 'Failed to generate explanation' } }));
    throw new Error(err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function postQuote(payload: QuoteRequest): Promise<QuoteResponse> {
  const res = await fetch(`${API_BASE}/quote`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: 'Failed to generate quote' } }));
    const detailMsg = Array.isArray(err.detail)
      ? err.detail.map((d: any) => d.msg || `${d.loc?.join('.')}: ${d.type}`).join(', ')
      : typeof err.detail === 'string'
      ? err.detail
      : err.error?.message;
    throw new Error(detailMsg || err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export interface User {
  id: string;
  name: string;
  email: string;
  role: string;
  created_at: string;
  consent_at: string;
  consent_text_version: string;
  age?: number | null;
  gender?: string | null;
  mobile?: string | null;
  preferred_language?: string;
  land_reference?: string | null;
  is_profile_complete?: boolean;
}

export interface ProfileUpdatePayload {
  name?: string;
  age?: number | null;
  gender: string;
  mobile: string;
  preferred_language?: string;
  land_reference: string;
  consent?: boolean;
}

export async function updateProfile(payload: ProfileUpdatePayload): Promise<User> {
  const res = await fetch(`${API_BASE}/auth/profile`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to update profile' }));
    throw new Error(err.detail || err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export interface RegisterPayload {
  name: string;
  email: string;
  password: string;
  confirm_password: string;
  consent: boolean;
  role?: string;
  age?: number | null;
  gender?: string;
  mobile?: string;
  preferred_language?: string;
  land_reference?: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface DeleteAccountPayload {
  password: string;
  confirm: boolean;
}

export async function loginDemoUser(): Promise<User> {
  const res = await fetch(`${API_BASE}/auth/demo`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({}),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Demo login failed' }));
    throw new Error(err.detail || err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function registerUser(payload: RegisterPayload): Promise<User> {
  const res = await fetch(`${API_BASE}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Registration failed' }));
    throw new Error(err.detail || err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function loginUser(payload: LoginPayload): Promise<User> {
  const res = await fetch(`${API_BASE}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Login failed' }));
    throw new Error(err.detail || err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function logoutUser(): Promise<{ status: string }> {
  const res = await fetch(`${API_BASE}/auth/logout`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
  });
  if (!res.ok) {
    throw new Error(`Logout failed: HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchMe(): Promise<User | null> {
  try {
    const res = await fetch(`${API_BASE}/auth/session`, {
      credentials: 'include',
    });
    if (!res.ok) return null;
    const data = await res.json();
    return data && data.authenticated ? data.user : null;
  } catch {
    return null;
  }
}

export async function deleteAccount(payload: DeleteAccountPayload): Promise<{ status: string }> {
  const res = await fetch(`${API_BASE}/auth/me`, {
    method: 'DELETE',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: 'Failed to delete account' }));
    throw new Error(err.detail || err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchMyPolicies(): Promise<PolicyRecord[]> {
  const res = await fetch(`${API_BASE}/policies/mine`, {
    credentials: 'include',
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch your policies: HTTP ${res.status}`);
  }
  return res.json();
}

export async function postIssuePolicy(payload: string | { quote_id?: string; applicant?: RegisterPayload; [key: string]: any }): Promise<PolicyRecord> {
  const body = typeof payload === 'string' ? { quote_id: payload } : payload;
  const res = await fetch(`${API_BASE}/policies`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: 'Failed to bind policy' } }));
    throw new Error(err.detail || err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchPolicies(district?: string, season?: string, riskTier?: number): Promise<PolicyRecord[]> {
  const params = new URLSearchParams();
  if (district) params.append('district', district);
  if (season) params.append('season', season);
  if (riskTier !== undefined) params.append('risk_tier', String(riskTier));
  const qs = params.toString() ? `?${params.toString()}` : '';
  const res = await fetch(`${API_BASE}/policies${qs}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch policy register: HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchAdvisory(district: string, crop: string, season?: string): Promise<FarmerAdvisoryResponse> {
  const qs = season ? `?season=${encodeURIComponent(season)}` : '';
  const res = await fetch(`${API_BASE}/advisory/${encodeURIComponent(district)}/${encodeURIComponent(crop)}${qs}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: 'Failed to fetch advisory' } }));
    throw new Error(err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchPortfolioRisk(season: string, state: string): Promise<PortfolioRiskResponse> {
  const res = await fetch(`${API_BASE}/portfolio/risk?season=${encodeURIComponent(season)}&state=${encodeURIComponent(state)}`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: 'Failed to fetch portfolio risk' } }));
    throw new Error(err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function postWhatIf(payload: WhatIfRequest): Promise<WhatIfResponse> {
  const res = await fetch(`${API_BASE}/what-if`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: 'Failed to execute what-if calculation' } }));
    throw new Error(err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchModelCard(): Promise<ModelCardResponse> {
  const res = await fetch(`${API_BASE}/model/card`);
  if (!res.ok) {
    throw new Error(`Failed to load model card: HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchPolicyDetail(policyId: string): Promise<PolicyDetailResponse> {
  const res = await fetch(`${API_BASE}/policies/${encodeURIComponent(policyId)}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch policy detail: HTTP ${res.status}`);
  }
  return res.json();
}

export async function postSimulatePolicyOutcome(policyId: string): Promise<SimulatedOutcomeResponse> {
  const res = await fetch(`${API_BASE}/policies/${encodeURIComponent(policyId)}/simulate-outcome`, {
    method: 'POST',
  });
  if (!res.ok) {
    throw new Error(`Failed to simulate outcome: HTTP ${res.status}`);
  }
  return res.json();
}

export async function postSimulateSeasonOutcomes(forceAll: boolean = false): Promise<SeasonSimulationResponse> {
  const res = await fetch(`${API_BASE}/policies/simulate-season-outcomes?force_all=${forceAll}`, {
    method: 'POST',
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: 'Simulation failed' } }));
    throw new Error(err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export interface Scheme {
  id: string;
  name: string;
  type: 'government' | 'private';
  kind?: 'rule' | 'fixed_share' | 'info';
  origin?: 'official' | 'proposed' | 'user_added' | 'reference' | 'built_in' | 'linked_real';
  share_percent?: number;
  rule_type?: string;
  parameterized?: boolean;
  disabled?: boolean;
  note?: string;
  eligible_crops: string[];
  eligible_seasons: string[];
  eligible_districts?: string[];
  description: string;
  source: string;
  verified: boolean;
  share_basis?: string;
  real_world_role?: string;
  tag?: string;
}

export interface ReferenceScheme {
  id: string;
  name: string;
  kind?: string;
  origin?: string;
  note: string;
  source: string;
}

export interface CreateSchemeRequest {
  name: string;
  type: 'government' | 'private';
  share_percent: number;
  description?: string;
  eligible_crops?: string[];
  eligible_seasons?: string[];
  eligible_districts?: string[];
}

export interface SchemesCatalogResponse {
  version: string;
  official_rules?: Scheme[];
  linked_programmes?: Scheme[];
  government: Scheme[];
  private: Scheme[];
  reference_only?: ReferenceScheme[];
  pmfby_parameters?: Record<string, any>;
  data_source: string;
  model_version: string;
}

export interface FundingQuoteRequest {
  quote_id?: string;
  district?: string;
  crop?: string;
  area_acres?: number;
  sum_insured_per_acre_inr?: number;
  sowing_date?: string;
  season?: string;
  year?: number;
  irrigated_fraction?: number;
  financing_term_instalments?: number;
  government_scheme_id?: string;
  private_scheme_id?: string;
}

export interface SchemePayerInfo {
  scheme?: string | null;
  percent: number;
  paise: number;
}

export interface CapTopupInfo {
  enabled: boolean;
  applied: boolean;
  percent: number;
  paise: number;
}

export interface FarmerPayerInfo {
  percent: number;
  paise: number;
}

export interface FundingQuoteResponse {
  quote_id?: string;
  total_premium_inr: number;
  premium_paise: number;
  government: SchemePayerInfo;
  private: SchemePayerInfo;
  cap_topup: CapTopupInfo;
  farmer: FarmerPayerInfo;
  raw_total_percent: number;
  adjusted: boolean;
  minimum_share_applied: boolean;
  cap_enabled: boolean;
  farmer_cap_applied: boolean;
  government_scheme?: Scheme;
  private_scheme?: Scheme;
  shares_percent: {
    government: number;
    private: number;
    farmer: number;
    cap_topup?: number;
  };
  shares_inr: {
    government: number;
    private: number;
    farmer: number;
    cap_topup?: number;
  };
  centre_inr?: number;
  state_inr?: number;
  centre_pct?: number;
  state_pct?: number;
  private_contribution_used_inr?: number;
  private_contribution_unused_inr?: number;
  rule_applied?: string;
  explanation: string;
  data_source: string;
  model_version: string;
}

export async function fetchEligibleSchemes(crop?: string, season?: string, district?: string): Promise<SchemesCatalogResponse> {
  const params = new URLSearchParams();
  if (crop) params.append('crop', crop);
  if (season) params.append('season', season);
  if (district) params.append('district', district);
  const q = params.toString() ? `?${params.toString()}` : '';
  const res = await fetch(`${API_BASE}/schemes${q}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch scheme catalog: HTTP ${res.status}`);
  }
  return res.json();
}

export async function postFundingQuote(payload: FundingQuoteRequest, signal?: AbortSignal): Promise<FundingQuoteResponse> {
  const res = await fetch(`${API_BASE}/quote/funding`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: `HTTP ${res.status}` } }));
    throw new Error(err.error?.message || err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function createCustomScheme(payload: CreateSchemeRequest): Promise<Scheme> {
  const res = await fetch(`${API_BASE}/schemes`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: `HTTP ${res.status}` } }));
    const detailMsg = Array.isArray(err.detail)
      ? err.detail.map((d: any) => d.msg || `${d.loc?.join('.')}: ${d.type}`).join(', ')
      : typeof err.detail === 'string'
      ? err.detail
      : err.error?.message;
    throw new Error(detailMsg || err.error?.message || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function deleteCustomScheme(schemeId: string): Promise<{ message: string; id: string }> {
  const res = await fetch(`${API_BASE}/schemes/${encodeURIComponent(schemeId)}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: `HTTP ${res.status}` } }));
    throw new Error(err.error?.message || err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchRegisterSummary(): Promise<RegisterSummaryResponse> {
  const res = await fetch(`${API_BASE}/portfolio/register-summary`);
  if (!res.ok) {
    throw new Error(`Failed to fetch register summary: HTTP ${res.status}`);
  }
  return res.json();
}

export interface AssistantRequest {
  message: string;
  route: string;
  audience?: 'farmer' | 'insurer';
  quote_id?: string;
  policy_id?: string;
  language?: 'en' | 'hi' | 'mr';
}

export interface AssistantResponse {
  reply: string;
  source_entries: string[];
  mode: 'ai' | 'fallback';
  disclaimer: string;
}

export async function postAssistant(payload: AssistantRequest): Promise<AssistantResponse> {
  const res = await fetch(`${API_BASE}/assistant`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (res.status === 429) {
    throw new Error('Rate limit exceeded. Please wait 60 seconds before asking another question.');
  }
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: `HTTP ${res.status}` } }));
    throw new Error(err.error?.message || err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export interface SeasonWindowMeta {
  start_month: number;
  start_day: number;
  end_month: number;
  end_day: number;
  label: string;
}

export interface SowingWindowLimitsMeta {
  max_days_ahead: number;
  backtest_mode: boolean;
  max_oni_staleness_months: number;
  max_oni_cache_staleness_months: number;
}

export interface MinMaxRangeMeta {
  min: number;
  max: number;
  default?: number | null;
}

export interface AssumptionsMeta {
  loss_severity_pct: number;
  loading_pct: number;
  parameter_uncertainty_band_pct: number;
  farmer_cap_enabled: boolean;
  farmer_cap_per_acre_inr: number;
  farmer_min_share_percent: number;
  funding_gov_default_pct: number;
  funding_private_default_pct: number;
  instalment_rate_default_pct: number;
  instalment_rate_cap_pct: number;
  instalment_n_default: number;
  naive_baseline_loss_ratio_pct: number;
  vulnerability_window_days: string;
  dgp_version: string;
  dgp_shape_rho: number;
  dgp_scale_lambda: number;
}

export interface RiskTierMeta {
  tier: number;
  code: string;
  label: string;
  short_label: string;
  min_multiplier?: number | null;
  max_multiplier?: number | null;
  legacy_prob_cutoff_pct?: number | null;
  description: string;
}

export interface FinancingRateOptionMeta {
  rate_pct: number;
  label: string;
}

export interface ValidationLimitsMeta {
  area_acres: MinMaxRangeMeta;
  sum_insured_per_acre_inr: MinMaxRangeMeta;
  instalments: MinMaxRangeMeta;
  interest_rate_pct: MinMaxRangeMeta;
  custom_scheme_share_pct: MinMaxRangeMeta;
  custom_scheme_name_len: MinMaxRangeMeta;
  age: MinMaxRangeMeta;
  password_len: MinMaxRangeMeta;
  full_name_len: MinMaxRangeMeta;
  land_ref_max_len: number;
  no_land_record_value: string;
  consent_version: string;
  languages: string[];
  genders: string[];
  what_if_portfolio_size: MinMaxRangeMeta;
  what_if_sum_insured_inr: MinMaxRangeMeta;
  assistant_max_chars: number;
}

export interface ClimateBannerMeta {
  latest_observed_oni: number;
  latest_observed_oni_period: string;
  latest_observed_oni_status: string;
  current_enso_phase: string;
  default_season_label: string;
  enso_el_nino_threshold: number;
  enso_la_nina_threshold: number;
  oni_source_label: string;
}

export interface ScenarioOptionMeta {
  key: string;
  name: string;
  label: string;
  lagged_oni: number;
  antecedent_rf_dev_pct: number;
  description: string;
}

export interface MetaResponse {
  data_source: string;
  model_version: string;
  pilot_state: string;
  districts: string[];
  seasons: string[];
  crops: string[];
  crops_by_season: Record<string, string[]>;
  crop_maturity_days: Record<string, number>;
  season_windows: Record<string, SeasonWindowMeta>;
  off_season_window_label: string;
  sowing_window_limits: SowingWindowLimitsMeta;
  quote_validity_days: number;
  model_family: string;
  training_period_label: string;
  temporal_holdout_train_label: string;
  temporal_holdout_test_label: string;
  spatial_holdout_train_districts: number;
  spatial_holdout_test_districts: number;
  assumptions: AssumptionsMeta;
  risk_tiers: RiskTierMeta[];
  validation: ValidationLimitsMeta;
  climate_banner: ClimateBannerMeta;
  scenarios: ScenarioOptionMeta[];
  financing_term_options: number[];
  financing_rate_options: FinancingRateOptionMeta[];
  statuses: string[];
  helplines: Record<string, string>;
  demo_account_label: string;
}

export async function fetchMeta(): Promise<MetaResponse> {
  const res = await fetch(`${API_BASE}/meta`);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ error: { message: 'Failed to load platform metadata' } }));
    throw new Error(err.error?.message || err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

