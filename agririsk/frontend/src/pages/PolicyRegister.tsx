import React, { useState, useMemo, useEffect } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { AppShell } from '../components/AppShell';
import { SectionHeading } from '../components/SectionHeading';
import { DataTag } from '../components/DataTag';
import { ErrorState } from '../components/ErrorState';
import {
  fetchPolicies,
  fetchPolicyDetail,
  postSimulateSeasonOutcomes,
  postSimulatePolicyOutcome,
} from '../lib/api';
import type {
  PolicyRecord,
  PolicyDetailResponse,
  SeasonSimulationResponse,
} from '../lib/api';
import {
  formatCurrencyPaisa,
} from '../lib/formatters';

const DISTRICTS = [
  'All', 'Akola', 'Amravati', 'Buldhana', 'Washim', 'Yavatmal', 'Wardha',
  'Nagpur', 'Chandrapur', 'Nanded', 'Parbhani', 'Beed', 'Jalna'
];

const CROPS = ['All', 'Soybean', 'Cotton', 'Pigeon Pea', 'Jowar', 'Rice', 'Gram', 'Wheat'];
const SEASONS = ['All', 'Kharif', 'Rabi'];
const TIERS = [
  { value: 'All', label: 'All Tiers' },
  { value: '1', label: 'Tier 1 — Standard Cover' },
  { value: '2', label: 'Tier 2 — Elevated Cover' },
  { value: '3', label: 'Tier 3 — High Risk Cover' },
];
const STATUSES = ['All', 'Active', 'Claimed', 'Matured'];

type SortKey =
  | 'policy_id'
  | 'district'
  | 'crop'
  | 'season'
  | 'area_acres'
  | 'sum_insured'
  | 'risk_tier'
  | 'gross_premium'
  | 'farmer_premium'
  | 'status'
  | 'simulated_outcome';

type SortDirection = 'asc' | 'desc';

export const PolicyRegister: React.FC = () => {
  const queryClient = useQueryClient();

  // Filter States
  const [districtFilter, setDistrictFilter] = useState('All');
  const [cropFilter, setCropFilter] = useState('All');
  const [seasonFilter, setSeasonFilter] = useState('All');
  const [tierFilter, setTierFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');

  // Sorting State
  const [sortKey, setSortKey] = useState<SortKey>('policy_id');
  const [sortDirection, setSortDirection] = useState<SortDirection>('desc');

  // Pagination State
  const [pageSize, setPageSize] = useState<number>(10);
  const [currentPage, setCurrentPage] = useState<number>(1);

  // Selected Policy for Detail Drawer
  const [searchParams] = useSearchParams();
  const drawerParam = searchParams.get('drawer');
  const [selectedPolicyId, setSelectedPolicyId] = useState<string | null>(drawerParam && drawerParam !== 'true' ? drawerParam : null);

  // Season Simulation Comparison State
  const [simulationResult, setSimulationResult] = useState<SeasonSimulationResponse | null>(null);

  // 1. Fetch Policies from Ledger
  const {
    data: policies,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery<PolicyRecord[]>({
    queryKey: ['policies', districtFilter, seasonFilter, tierFilter],
    queryFn: () => {
      const d = districtFilter === 'All' ? undefined : districtFilter;
      const s = seasonFilter === 'All' ? undefined : seasonFilter;
      const t = tierFilter === 'All' ? undefined : Number(tierFilter);
      return fetchPolicies(d, s, t);
    },
  });

  useEffect(() => {
    if (drawerParam) {
      if (drawerParam !== 'true') {
        setSelectedPolicyId(drawerParam);
      } else if (policies && policies.length > 0) {
        setSelectedPolicyId(policies[0].policy_id);
      }
    }
  }, [drawerParam, policies]);

  // 2. Fetch Selected Policy Detail
  const {
    data: policyDetail,
    isLoading: isDetailLoading,
    refetch: refetchDetail,
  } = useQuery<PolicyDetailResponse>({
    queryKey: ['policyDetail', selectedPolicyId],
    queryFn: () => fetchPolicyDetail(selectedPolicyId!),
    enabled: !!selectedPolicyId,
  });

  // 3. Batch Season Simulation Mutation
  const simulateSeasonMutation = useMutation({
    mutationFn: (forceAll: boolean) => postSimulateSeasonOutcomes(forceAll),
    onSuccess: (data) => {
      setSimulationResult(data);
      queryClient.invalidateQueries({ queryKey: ['policies'] });
      queryClient.invalidateQueries({ queryKey: ['portfolioRisk'] });
      queryClient.invalidateQueries({ queryKey: ['registerSummary'] });
      if (selectedPolicyId) {
        queryClient.invalidateQueries({ queryKey: ['policyDetail', selectedPolicyId] });
      }
    },
  });

  // 4. Single Policy Simulation Mutation (inside Drawer)
  const simulateSingleMutation = useMutation({
    mutationFn: (id: string) => postSimulatePolicyOutcome(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['policies'] });
      queryClient.invalidateQueries({ queryKey: ['registerSummary'] });
      refetchDetail();
    },
  });

  // Handle Sort Change with accessibility feedback
  const handleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc');
    } else {
      setSortKey(key);
      setSortDirection('asc');
    }
    setCurrentPage(1);
  };

  // Filter & Sort Policies
  const filteredAndSortedPolicies = useMemo(() => {
    if (!policies) return [];
    let list = [...policies];

    if (cropFilter !== 'All') {
      list = list.filter((p) => p.crop.toLowerCase() === cropFilter.toLowerCase());
    }
    if (statusFilter !== 'All') {
      list = list.filter((p) => p.status.toLowerCase() === statusFilter.toLowerCase());
    }

    list.sort((a, b) => {
      let aVal: any;
      let bVal: any;

      switch (sortKey) {
        case 'policy_id':
          aVal = a.policy_id;
          bVal = b.policy_id;
          break;
        case 'district':
          aVal = a.district;
          bVal = b.district;
          break;
        case 'crop':
          aVal = a.crop;
          bVal = b.crop;
          break;
        case 'season':
          aVal = `${a.season} ${a.year}`;
          bVal = `${b.season} ${b.year}`;
          break;
        case 'area_acres':
          aVal = a.area_acres ?? 0;
          bVal = b.area_acres ?? 0;
          break;
        case 'sum_insured':
          aVal = a.total_sum_insured_inr ?? (a.sum_insured_lakh * 100000);
          bVal = b.total_sum_insured_inr ?? (b.sum_insured_lakh * 100000);
          break;
        case 'risk_tier':
          aVal = a.risk_tier;
          bVal = b.risk_tier;
          break;
        case 'gross_premium':
          aVal = a.gross_premium_inr ?? (a.premium_lakh * 100000);
          bVal = b.gross_premium_inr ?? (b.premium_lakh * 100000);
          break;
        case 'farmer_premium':
          aVal = a.farmer_premium_inr ?? (a.farmer_premium_lakh * 100000);
          bVal = b.farmer_premium_inr ?? (b.farmer_premium_lakh * 100000);
          break;
        case 'status':
          aVal = a.status;
          bVal = b.status;
          break;
        case 'simulated_outcome':
          aVal = a.latest_outcome ? (a.latest_outcome.event_triggered ? 1 : 0) : -1;
          bVal = b.latest_outcome ? (b.latest_outcome.event_triggered ? 1 : 0) : -1;
          break;
        default:
          aVal = a.policy_id;
          bVal = b.policy_id;
      }

      if (typeof aVal === 'string') {
        return sortDirection === 'asc'
          ? aVal.localeCompare(bVal)
          : bVal.localeCompare(aVal);
      }
      return sortDirection === 'asc' ? aVal - bVal : bVal - aVal;
    });

    return list;
  }, [policies, cropFilter, statusFilter, sortKey, sortDirection]);

  // Paginated Rows
  const totalItems = filteredAndSortedPolicies.length;
  const totalPages = Math.max(1, Math.ceil(totalItems / pageSize));
  const paginatedPolicies = useMemo(() => {
    const start = (currentPage - 1) * pageSize;
    return filteredAndSortedPolicies.slice(start, start + pageSize);
  }, [filteredAndSortedPolicies, currentPage, pageSize]);

  // Compute Funding Summary for the entire register
  const fundingSummary = useMemo(() => {
    if (!policies || policies.length === 0) {
      return {
        totalUnits: 0,
        totalPremium: 0,
        govtTotal: 0,
        csrTotal: 0,
        farmerTotal: 0,
        govtPct: 67.0,
        csrPct: 30.0,
        farmerPct: 3.0,
      };
    }
    const totalPremium = policies.reduce((acc, p) => acc + (p.gross_premium_inr ?? (p.premium_lakh * 100000)), 0);
    const farmerTotal = policies.reduce((acc, p) => acc + (p.farmer_premium_inr ?? (p.farmer_premium_lakh * 100000)), 0);
    const govtTotal = policies.reduce((acc, p) => acc + (p.govt_premium_inr ?? 0), 0);
    const csrTotal = policies.reduce((acc, p) => acc + (p.csr_premium_inr ?? 0), 0);

    const effGovt = govtTotal > 0 ? govtTotal : totalPremium * 0.67;
    const effCsr = csrTotal > 0 ? csrTotal : totalPremium * 0.30;

    return {
      totalUnits: policies.length,
      totalPremium,
      govtTotal: effGovt,
      csrTotal: effCsr,
      farmerTotal,
      govtPct: totalPremium > 0 ? (effGovt / totalPremium) * 100 : 67.0,
      csrPct: totalPremium > 0 ? (effCsr / totalPremium) * 100 : 30.0,
      farmerPct: totalPremium > 0 ? (farmerTotal / totalPremium) * 100 : 3.0,
    };
  }, [policies]);

  // Export visible/filtered rows to CSV
  const handleExportCSV = () => {
    if (filteredAndSortedPolicies.length === 0) return;

    const headers = [
      'Policy ID',
      'Quote ID',
      'District',
      'Crop',
      'Season',
      'Year',
      'Area (Acres)',
      'Sum Insured (INR)',
      'Risk Tier',
      'Gross Premium (INR)',
      'Farmer Share (INR)',
      'Status',
      'Simulated Trigger',
      'Trigger Day',
      'Failure Stage',
      'Simulated Claim (INR)',
    ];

    const rows = filteredAndSortedPolicies.map((p) => [
      p.policy_id,
      p.quote_id,
      p.district,
      p.crop,
      p.season,
      p.year,
      p.area_acres ?? '',
      p.total_sum_insured_inr ?? Math.round(p.sum_insured_lakh * 100000),
      `Tier ${p.risk_tier}`,
      p.gross_premium_inr ?? Math.round(p.premium_lakh * 100000),
      p.farmer_premium_inr ?? Math.round(p.farmer_premium_lakh * 100000),
      p.status,
      p.latest_outcome ? (p.latest_outcome.event_triggered ? 'YES' : 'NO') : 'PENDING',
      p.latest_outcome?.trigger_day_since_sowing ?? '',
      p.latest_outcome?.failure_stage ?? '',
      p.latest_outcome?.simulated_claim_inr ?? 0,
    ]);

    const csvContent =
      'data:text/csv;charset=utf-8,' +
      [headers.join(','), ...rows.map((e) => e.map((val) => `"${String(val).replace(/"/g, '""')}"`).join(','))].join('\n');

    const encodedUri = encodeURI(csvContent);
    const link = document.createElement('a');
    link.setAttribute('href', encodedUri);
    link.setAttribute('download', `agririsk_policy_register_${new Date().toISOString().slice(0, 10)}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <AppShell
      season="Kharif 2026"
      ensoPhase="El Niño"
      oniAnomaly={2.46}
      oniPeriod="MAM 2026"
      oniStatus="observed"
    >
      <div className="space-y-6">
        {/* Module Header & Action Controls */}
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--border-ledger)] pb-4">
          <div>
            <SectionHeading
              title="Notified Area Policy Register"
              subtitle="Auditable ledger of bound agricultural insurance contracts under Pacific climate anomaly ratings."
              metaSlot={<DataTag isSimulated />}
            />
            <p className="text-[12px] text-[var(--ink-secondary)] mt-1">
              Risk is evaluated at notified district &times; crop unit level. Contracts are bound without individual rating or refusal of cover.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {/* Simulate Season Outcomes Control */}
            <button
              type="button"
              onClick={() => simulateSeasonMutation.mutate(true)}
              disabled={simulateSeasonMutation.isPending || !policies || policies.length === 0}
              className="py-2 px-3.5 bg-amber-800 hover:bg-amber-900 text-white font-medium text-[12px] rounded-xs flex items-center gap-2 shadow-xs transition-colors disabled:opacity-50"
            >
              <span>⚡</span>
              <span>
                {simulateSeasonMutation.isPending
                  ? 'Simulating Harvest Draws...'
                  : 'Simulate Season Outcomes'}
              </span>
            </button>

            {/* CSV Export Button */}
            <button
              type="button"
              onClick={handleExportCSV}
              disabled={filteredAndSortedPolicies.length === 0}
              className="py-2 px-3.5 bg-white hover:bg-[var(--bg-subtle)] text-[var(--ink-primary)] border border-[var(--border-ledger)] font-medium text-[12px] rounded-xs flex items-center gap-1.5 transition-colors disabled:opacity-50"
            >
              <span>📥</span>
              <span>Export Visible Rows (CSV)</span>
            </button>

            {/* Refresh Ledger */}
            <button
              type="button"
              onClick={() => refetch()}
              className="py-2 px-3 bg-white hover:bg-[var(--bg-subtle)] text-[var(--ink-secondary)] border border-[var(--border-ledger)] font-medium text-[12px] rounded-xs transition-colors"
            >
              Refresh
            </button>
          </div>
        </div>

        {/* =========================================================================
            SIMULATION HONEST COMPARISON BANNER
            ========================================================================= */}
        {simulationResult && (
          <div className="p-4 bg-amber-50/70 border border-amber-300 text-[13px] text-[var(--ink-primary)] space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-200 pb-2">
              <div className="flex items-center gap-2">
                <span className="font-bold text-[14px] text-amber-900 font-serif">
                  Seasonal Harvest Draw Results &mdash; Actuarial Comparison
                </span>
                <span className="text-[11px] font-mono bg-amber-200/80 text-amber-900 px-2 py-0.5 rounded-xs">
                  {simulationResult.total_policies_simulated} Policies Drawn
                </span>
              </div>
              <button
                type="button"
                onClick={() => setSimulationResult(null)}
                className="text-[11px] underline text-amber-900 hover:text-black"
              >
                Dismiss Comparison
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 py-1">
              <div className="p-2.5 bg-white border border-amber-200">
                <span className="text-[11px] uppercase font-medium text-[var(--ink-tertiary)] block">
                  Simulated Claim Triggers:
                </span>
                <span className="text-[18px] font-bold font-mono text-[var(--hazard-critical)]">
                  {simulationResult.triggered_claims_count}
                </span>
                <span className="text-[11px] text-[var(--ink-secondary)] block">
                  Realized Bernoulli draws
                </span>
              </div>

              <div className="p-2.5 bg-white border border-amber-200">
                <span className="text-[11px] uppercase font-medium text-[var(--ink-tertiary)] block">
                  Quoted Expected Claims:
                </span>
                <span className="text-[18px] font-bold font-mono text-[var(--ink-primary)]">
                  {simulationResult.quoted_expected_claims.toFixed(2)}
                </span>
                <span className="text-[11px] text-[var(--ink-secondary)] block">
                  Theoretical sum of probabilities (&sum; P)
                </span>
              </div>

              <div className="p-2.5 bg-white border border-amber-200">
                <span className="text-[11px] uppercase font-medium text-[var(--ink-tertiary)] block">
                  Simulated Claims Payout:
                </span>
                <span className="text-[16px] font-bold font-mono text-[var(--hazard-critical)]">
                  {formatCurrencyPaisa(simulationResult.total_simulated_claims_inr)}
                </span>
                <span className="text-[11px] text-[var(--ink-secondary)] block">
                  60% severity on triggered units
                </span>
              </div>

              <div className="p-2.5 bg-white border border-amber-200">
                <span className="text-[11px] uppercase font-medium text-[var(--ink-tertiary)] block">
                  Quoted Expected Loss:
                </span>
                <span className="text-[16px] font-bold font-mono text-[var(--ink-primary)]">
                  {formatCurrencyPaisa(simulationResult.total_expected_loss_inr)}
                </span>
                <span className="text-[11px] text-[var(--ink-secondary)] block">
                  Actuarial burn cost
                </span>
              </div>
            </div>

            {/* Honest Technical Explanation Callout */}
            <div className="p-2.5 bg-white border border-stone-200 text-[12px] leading-relaxed text-[var(--ink-secondary)]">
              <strong className="text-[var(--ink-primary)]">Honest Actuarial Evaluation:</strong>{' '}
              {simulationResult.difference_explanation}
            </div>
          </div>
        )}

        {/* =========================================================================
            FUNDING SUMMARY PANEL (Proposed Modified Model)
            ========================================================================= */}
        <div className="p-4 bg-[var(--bg-surface)] border border-[var(--border-ledger)] space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-ledger)] pb-2">
            <div>
              <h3 className="font-serif font-bold text-[14px] text-[var(--ink-primary)]">
                Portfolio Premium Funding Split (All Registered Units)
              </h3>
              <p className="text-[11px] text-[var(--ink-secondary)]">
                Sponsor contributions are a proposed model, not an existing scheme. Shares sum strictly to 100.0%.
              </p>
            </div>
            <span className="text-[11px] font-mono text-[var(--ink-tertiary)]">
              {fundingSummary.totalUnits} Active Contracts
            </span>
          </div>

          {/* Funding Summary Bar */}
          <div
            role="img"
            aria-label={`Funding distribution: Govt ${fundingSummary.govtPct.toFixed(1)}%, Sponsor ${fundingSummary.csrPct.toFixed(1)}%, Farmer ${fundingSummary.farmerPct.toFixed(1)}%`}
            className="h-6 w-full bg-stone-200 rounded-xs flex overflow-hidden border border-[var(--border-ledger)] text-[10px] font-mono font-bold text-white select-none"
          >
            <div
              style={{ width: `${fundingSummary.govtPct}%` }}
              className="bg-stone-700 flex items-center justify-center px-1 overflow-hidden"
              title={`Government Subsidy: ${formatCurrencyPaisa(fundingSummary.govtTotal)}`}
            >
              <span className="truncate">Govt {fundingSummary.govtPct.toFixed(1)}%</span>
            </div>
            <div
              style={{ width: `${fundingSummary.csrPct}%` }}
              className="bg-amber-700 flex items-center justify-center px-1 overflow-hidden"
              title={`CSR Sponsor: ${formatCurrencyPaisa(fundingSummary.csrTotal)}`}
            >
              <span className="truncate">CSR {fundingSummary.csrPct.toFixed(1)}%</span>
            </div>
            <div
              style={{ width: `${fundingSummary.farmerPct}%` }}
              className="bg-emerald-700 flex items-center justify-center px-1 overflow-hidden"
              title={`Farmer Net: ${formatCurrencyPaisa(fundingSummary.farmerTotal)}`}
            >
              <span className="truncate">{fundingSummary.farmerPct.toFixed(1)}%</span>
            </div>
          </div>

          {/* Exact INR Metrics Grid */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1 text-[12px]">
            <div className="p-2.5 bg-[var(--bg-subtle)] border border-[var(--border-ledger)]">
              <span className="text-[10px] uppercase font-medium text-[var(--ink-tertiary)] block">Total Premium:</span>
              <span className="text-[15px] font-bold font-mono text-[var(--ink-primary)]">
                {formatCurrencyPaisa(fundingSummary.totalPremium)}
              </span>
            </div>
            <div className="p-2.5 bg-stone-50 border border-[var(--border-ledger)]">
              <span className="text-[10px] uppercase font-medium text-[var(--ink-tertiary)] block">Govt Subsidy:</span>
              <span className="text-[15px] font-bold font-mono text-[var(--ink-primary)]">
                {formatCurrencyPaisa(fundingSummary.govtTotal)}
              </span>
            </div>
            <div className="p-2.5 bg-amber-50/50 border border-amber-200">
              <span className="text-[10px] uppercase font-medium text-amber-900 block">Sponsor Contribution:</span>
              <span className="text-[15px] font-bold font-mono text-amber-900">
                {formatCurrencyPaisa(fundingSummary.csrTotal)}
              </span>
            </div>
            <div className="p-2.5 bg-emerald-50/50 border border-emerald-200">
              <span className="text-[10px] uppercase font-medium text-emerald-900 block">Farmer Net Share:</span>
              <span className="text-[15px] font-bold font-mono text-emerald-900">
                {formatCurrencyPaisa(fundingSummary.farmerTotal)}
              </span>
            </div>
          </div>
        </div>

        {/* =========================================================================
            FILTER CONTROLS STRIP
            ========================================================================= */}
        <div className="bg-[var(--bg-surface)] p-4 border border-[var(--border-ledger)] space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-ledger)] pb-2 text-[12px]">
            <span className="font-semibold uppercase tracking-wider text-[var(--ink-tertiary)]">
              Ledger Query Filters
            </span>
            <span className="text-[11px] text-[var(--ink-secondary)]">
              Showing <strong>{filteredAndSortedPolicies.length}</strong> of <strong>{policies?.length ?? 0}</strong> contracts
            </span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-[12px]">
            {/* District Filter */}
            <div>
              <label htmlFor="filter-district" className="block text-[10px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                District
              </label>
              <select
                id="filter-district"
                value={districtFilter}
                onChange={(e) => { setDistrictFilter(e.target.value); setCurrentPage(1); }}
                className="w-full bg-white border border-[var(--border-ledger)] px-2.5 py-1.5 text-[12px]"
              >
                {DISTRICTS.map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </select>
            </div>

            {/* Crop Filter */}
            <div>
              <label htmlFor="filter-crop" className="block text-[10px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                Crop
              </label>
              <select
                id="filter-crop"
                value={cropFilter}
                onChange={(e) => { setCropFilter(e.target.value); setCurrentPage(1); }}
                className="w-full bg-white border border-[var(--border-ledger)] px-2.5 py-1.5 text-[12px]"
              >
                {CROPS.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>

            {/* Season Filter */}
            <div>
              <label htmlFor="filter-season" className="block text-[10px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                Season
              </label>
              <select
                id="filter-season"
                value={seasonFilter}
                onChange={(e) => { setSeasonFilter(e.target.value); setCurrentPage(1); }}
                className="w-full bg-white border border-[var(--border-ledger)] px-2.5 py-1.5 text-[12px]"
              >
                {SEASONS.map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>

            {/* Tier Filter */}
            <div>
              <label htmlFor="filter-tier" className="block text-[10px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                Risk Tier
              </label>
              <select
                id="filter-tier"
                value={tierFilter}
                onChange={(e) => { setTierFilter(e.target.value); setCurrentPage(1); }}
                className="w-full bg-white border border-[var(--border-ledger)] px-2.5 py-1.5 text-[12px]"
              >
                {TIERS.map((t) => (
                  <option key={t.value} value={t.value}>{t.label}</option>
                ))}
              </select>
            </div>

            {/* Status Filter */}
            <div>
              <label htmlFor="filter-status" className="block text-[10px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                Policy Status
              </label>
              <select
                id="filter-status"
                value={statusFilter}
                onChange={(e) => { setStatusFilter(e.target.value); setCurrentPage(1); }}
                className="w-full bg-white border border-[var(--border-ledger)] px-2.5 py-1.5 text-[12px]"
              >
                {STATUSES.map((st) => (
                  <option key={st} value={st}>{st}</option>
                ))}
              </select>
            </div>
          </div>
        </div>

        {/* =========================================================================
            DENSE SORTABLE LEDGER TABLE
            ========================================================================= */}
        <div className="bg-white border border-[var(--border-ledger)] overflow-hidden shadow-xs">
          {isLoading && (
            <div className="p-12 text-center text-[var(--ink-secondary)] text-[13px] animate-pulse">
              Loading policy register entries from database...
            </div>
          )}

          {isError && (
            <div className="p-6">
              <ErrorState
                title="Failed to Load Register"
                message={error?.message || 'Database connection error.'}
                onRetry={() => refetch()}
              />
            </div>
          )}

          {!isLoading && !isError && filteredAndSortedPolicies.length === 0 && (
            <div className="p-12 text-center space-y-3">
              <div className="font-serif text-[18px] text-[var(--ink-primary)]">
                No matching policies found in the register
              </div>
              <p className="text-[13px] text-[var(--ink-secondary)] max-w-md mx-auto leading-relaxed">
                {policies && policies.length > 0
                  ? 'Try adjusting your active query filters above to view other registered notified area units.'
                  : 'The policy register is currently empty. Generate an actuarial quote in the Apply & Quote module to bind your first policy.'}
              </p>
              <Link
                to="/apply"
                className="inline-block mt-2 py-2 px-5 bg-[var(--ink-primary)] text-white text-[13px] font-medium rounded-xs hover:bg-stone-800 transition-colors"
              >
                Open Apply &amp; Quote Module &rarr;
              </Link>
            </div>
          )}

          {!isLoading && !isError && filteredAndSortedPolicies.length > 0 && (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-[12px] tabular-nums divide-y divide-[var(--border-ledger)] text-left">
                  <thead className="bg-[var(--bg-subtle)] text-[11px] text-[var(--ink-tertiary)] uppercase font-semibold select-none">
                    <tr>
                      {/* 1. Policy ID */}
                      <th className="py-2.5 px-3">
                        <button
                          type="button"
                          onClick={() => handleSort('policy_id')}
                          aria-sort={sortKey === 'policy_id' ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className="flex items-center gap-1 hover:text-[var(--ink-primary)] font-semibold"
                        >
                          <span>Policy ID</span>
                          <span className="font-mono text-[10px]">{sortKey === 'policy_id' ? (sortDirection === 'asc' ? '▲' : '▼') : '↕'}</span>
                        </button>
                      </th>

                      {/* 2. District */}
                      <th className="py-2.5 px-2.5">
                        <button
                          type="button"
                          onClick={() => handleSort('district')}
                          aria-sort={sortKey === 'district' ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className="flex items-center gap-1 hover:text-[var(--ink-primary)] font-semibold"
                        >
                          <span>District</span>
                          <span className="font-mono text-[10px]">{sortKey === 'district' ? (sortDirection === 'asc' ? '▲' : '▼') : '↕'}</span>
                        </button>
                      </th>

                      {/* 3. Crop */}
                      <th className="py-2.5 px-2.5">
                        <button
                          type="button"
                          onClick={() => handleSort('crop')}
                          aria-sort={sortKey === 'crop' ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className="flex items-center gap-1 hover:text-[var(--ink-primary)] font-semibold"
                        >
                          <span>Crop</span>
                          <span className="font-mono text-[10px]">{sortKey === 'crop' ? (sortDirection === 'asc' ? '▲' : '▼') : '↕'}</span>
                        </button>
                      </th>

                      {/* 4. Season */}
                      <th className="py-2.5 px-2.5">
                        <button
                          type="button"
                          onClick={() => handleSort('season')}
                          aria-sort={sortKey === 'season' ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className="flex items-center gap-1 hover:text-[var(--ink-primary)] font-semibold"
                        >
                          <span>Season</span>
                          <span className="font-mono text-[10px]">{sortKey === 'season' ? (sortDirection === 'asc' ? '▲' : '▼') : '↕'}</span>
                        </button>
                      </th>

                      {/* 5. Area */}
                      <th className="py-2.5 px-2 text-right">
                        <button
                          type="button"
                          onClick={() => handleSort('area_acres')}
                          aria-sort={sortKey === 'area_acres' ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className="w-full flex items-center justify-end gap-1 hover:text-[var(--ink-primary)] font-semibold"
                        >
                          <span>Area</span>
                          <span className="font-mono text-[10px]">{sortKey === 'area_acres' ? (sortDirection === 'asc' ? '▲' : '▼') : '↕'}</span>
                        </button>
                      </th>

                      {/* 6. Sum Insured */}
                      <th className="py-2.5 px-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleSort('sum_insured')}
                          aria-sort={sortKey === 'sum_insured' ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className="w-full flex items-center justify-end gap-1 hover:text-[var(--ink-primary)] font-semibold"
                        >
                          <span>Sum Insured (₹)</span>
                          <span className="font-mono text-[10px]">{sortKey === 'sum_insured' ? (sortDirection === 'asc' ? '▲' : '▼') : '↕'}</span>
                        </button>
                      </th>

                      {/* 7. Risk Tier */}
                      <th className="py-2.5 px-3 text-center">
                        <button
                          type="button"
                          onClick={() => handleSort('risk_tier')}
                          aria-sort={sortKey === 'risk_tier' ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className="w-full flex items-center justify-center gap-1 hover:text-[var(--ink-primary)] font-semibold"
                        >
                          <span>Tier</span>
                          <span className="font-mono text-[10px]">{sortKey === 'risk_tier' ? (sortDirection === 'asc' ? '▲' : '▼') : '↕'}</span>
                        </button>
                      </th>

                      {/* 8. Premium */}
                      <th className="py-2.5 px-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleSort('gross_premium')}
                          aria-sort={sortKey === 'gross_premium' ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className="w-full flex items-center justify-end gap-1 hover:text-[var(--ink-primary)] font-semibold"
                        >
                          <span>Premium (₹)</span>
                          <span className="font-mono text-[10px]">{sortKey === 'gross_premium' ? (sortDirection === 'asc' ? '▲' : '▼') : '↕'}</span>
                        </button>
                      </th>

                      {/* 9. Farmer Share */}
                      <th className="py-2.5 px-3 text-right">
                        <button
                          type="button"
                          onClick={() => handleSort('farmer_premium')}
                          aria-sort={sortKey === 'farmer_premium' ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className="w-full flex items-center justify-end gap-1 hover:text-[var(--ink-primary)] font-semibold"
                        >
                          <span>Farmer Net</span>
                          <span className="font-mono text-[10px]">{sortKey === 'farmer_premium' ? (sortDirection === 'asc' ? '▲' : '▼') : '↕'}</span>
                        </button>
                      </th>

                      {/* 10. Status */}
                      <th className="py-2.5 px-2.5 text-center">
                        <button
                          type="button"
                          onClick={() => handleSort('status')}
                          aria-sort={sortKey === 'status' ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className="w-full flex items-center justify-center gap-1 hover:text-[var(--ink-primary)] font-semibold"
                        >
                          <span>Status</span>
                          <span className="font-mono text-[10px]">{sortKey === 'status' ? (sortDirection === 'asc' ? '▲' : '▼') : '↕'}</span>
                        </button>
                      </th>

                      {/* 11. Simulated Outcome */}
                      <th className="py-2.5 px-3 text-center">
                        <button
                          type="button"
                          onClick={() => handleSort('simulated_outcome')}
                          aria-sort={sortKey === 'simulated_outcome' ? (sortDirection === 'asc' ? 'ascending' : 'descending') : 'none'}
                          className="w-full flex items-center justify-center gap-1 hover:text-[var(--ink-primary)] font-semibold"
                        >
                          <span>Outcome Draw</span>
                          <span className="font-mono text-[10px]">{sortKey === 'simulated_outcome' ? (sortDirection === 'asc' ? '▲' : '▼') : '↕'}</span>
                        </button>
                      </th>

                      {/* Detail Link */}
                      <th className="py-2.5 px-3 text-center">Action</th>
                    </tr>
                  </thead>

                  <tbody className="divide-y divide-[var(--border-ledger)] font-mono text-[12px]">
                    {paginatedPolicies.map((p) => {
                      const totalSI = p.total_sum_insured_inr ?? Math.round(p.sum_insured_lakh * 100000);
                      const grossPrem = p.gross_premium_inr ?? Math.round(p.premium_lakh * 100000);
                      const farmerPrem = p.farmer_premium_inr ?? Math.round(p.farmer_premium_lakh * 100000);
                      const outcome = p.latest_outcome;

                      return (
                        <tr
                          key={p.policy_id}
                          onClick={() => setSelectedPolicyId(p.policy_id)}
                          className={`cursor-pointer hover:bg-stone-50 transition-colors ${
                            selectedPolicyId === p.policy_id ? 'bg-amber-50/40' : ''
                          }`}
                        >
                          {/* ID */}
                          <td className="py-2.5 px-3 font-bold text-[var(--ink-primary)] font-mono">
                            {p.policy_id}
                          </td>

                          {/* District */}
                          <td className="py-2.5 px-2.5 font-sans font-medium text-[var(--ink-primary)]">
                            {p.district}
                          </td>

                          {/* Crop */}
                          <td className="py-2.5 px-2.5 font-sans font-medium">
                            {p.crop}
                          </td>

                          {/* Season */}
                          <td className="py-2.5 px-2.5 font-sans text-[var(--ink-secondary)]">
                            {p.season} {p.year}
                          </td>

                          {/* Area */}
                          <td className="py-2.5 px-2 text-right">
                            {p.area_acres != null ? `${p.area_acres} ac` : '—'}
                          </td>

                          {/* Sum Insured */}
                          <td className="py-2.5 px-3 text-right">
                            {formatCurrencyPaisa(totalSI)}
                          </td>

                          {/* Risk Tier (Words + Symbol Marker) */}
                          <td className="py-2.5 px-3 text-center font-sans">
                            <span
                              className={`inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-xs border ${
                                p.risk_tier === 1
                                  ? 'bg-emerald-50 text-emerald-800 border-emerald-300'
                                  : p.risk_tier === 2
                                  ? 'bg-amber-50 text-[var(--accent-ochre-dark)] border-amber-300'
                                  : 'bg-red-50 text-[var(--hazard-critical)] border-red-300'
                              }`}
                            >
                              <span aria-hidden="true">
                                {p.risk_tier === 1 ? '●' : p.risk_tier === 2 ? '▲' : '⚠️'}
                              </span>
                              <span>Tier {p.risk_tier}</span>
                            </span>
                          </td>

                          {/* Gross Premium */}
                          <td className="py-2.5 px-3 text-right">
                            {formatCurrencyPaisa(grossPrem)}
                          </td>

                          {/* Farmer Net Share */}
                          <td className="py-2.5 px-3 text-right text-emerald-900 font-semibold">
                            {formatCurrencyPaisa(farmerPrem)}
                          </td>

                          {/* Status */}
                          <td className="py-2.5 px-2.5 text-center font-sans">
                            <span
                              className={`text-[11px] px-2 py-0.5 rounded-xs font-medium ${
                                p.status === 'Active'
                                  ? 'bg-emerald-100 text-emerald-800'
                                  : p.status === 'Claimed'
                                  ? 'bg-red-100 text-red-800 font-bold'
                                  : 'bg-stone-200 text-stone-800'
                              }`}
                            >
                              {p.status}
                            </span>
                          </td>

                          {/* Simulated Outcome */}
                          <td className="py-2.5 px-3 text-center font-sans">
                            {outcome ? (
                              outcome.event_triggered ? (
                                <span
                                  className="text-[11px] px-2 py-0.5 bg-red-50 border border-red-200 text-[var(--hazard-critical)] font-bold rounded-xs"
                                  title={`Trigger Day: ${outcome.trigger_day_since_sowing} (${outcome.failure_stage}) — Payout: ${formatCurrencyPaisa(outcome.simulated_claim_inr)}`}
                                >
                                  💥 Trigger (Day {outcome.trigger_day_since_sowing})
                                </span>
                              ) : (
                                <span className="text-[11px] px-2 py-0.5 bg-emerald-50 border border-emerald-200 text-emerald-800 font-medium rounded-xs">
                                  ✓ No Trigger (Matured)
                                </span>
                              )
                            ) : (
                              <span className="text-[11px] text-[var(--ink-tertiary)] italic">
                                Pending Draw
                              </span>
                            )}
                          </td>

                          {/* Action */}
                          <td className="py-2.5 px-3 text-center font-sans">
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setSelectedPolicyId(p.policy_id);
                              }}
                              className="text-[11px] font-medium text-[var(--ink-secondary)] hover:text-black underline"
                            >
                              Details &rarr;
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Pagination Bar */}
              <div className="bg-[var(--bg-subtle)] p-3 border-t border-[var(--border-ledger)] flex flex-wrap items-center justify-between gap-3 text-[12px]">
                <div className="flex items-center gap-2">
                  <span className="text-[var(--ink-tertiary)]">Rows per page:</span>
                  <select
                    value={pageSize}
                    onChange={(e) => { setPageSize(Number(e.target.value)); setCurrentPage(1); }}
                    className="bg-white border border-[var(--border-ledger)] px-2 py-1 text-[12px] font-mono"
                  >
                    <option value={10}>10</option>
                    <option value={25}>25</option>
                    <option value={50}>50</option>
                  </select>
                  <span className="text-[var(--ink-tertiary)] ml-2">
                    Showing {(currentPage - 1) * pageSize + 1}–{Math.min(currentPage * pageSize, totalItems)} of {totalItems}
                  </span>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                    disabled={currentPage === 1}
                    className="py-1 px-3 bg-white border border-[var(--border-ledger)] hover:bg-stone-100 disabled:opacity-40 text-[12px]"
                  >
                    &larr; Previous
                  </button>
                  <span className="font-mono text-[11px]">
                    Page {currentPage} of {totalPages}
                  </span>
                  <button
                    type="button"
                    onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                    disabled={currentPage >= totalPages}
                    className="py-1 px-3 bg-white border border-[var(--border-ledger)] hover:bg-stone-100 disabled:opacity-40 text-[12px]"
                  >
                    Next &rarr;
                  </button>
                </div>
              </div>
            </>
          )}
        </div>

        {/* =========================================================================
            POLICY DETAIL DRAWER (SLIDE-OVER PANEL)
            ========================================================================= */}
        {selectedPolicyId && (
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="drawer-title"
            className="fixed inset-0 z-50 overflow-hidden bg-black/40 flex justify-end"
            onClick={() => setSelectedPolicyId(null)}
          >
            <div
              className="w-full max-w-2xl bg-[var(--bg-surface)] h-full shadow-2xl border-l border-[var(--border-ledger)] overflow-y-auto p-6 space-y-6"
              onClick={(e) => e.stopPropagation()}
            >
              {/* Drawer Header */}
              <div className="flex items-center justify-between border-b border-[var(--border-ledger)] pb-4">
                <div>
                  <span className="text-[11px] font-mono uppercase tracking-wider text-[var(--ink-tertiary)] block">
                    Notified Policy Ledger Record
                  </span>
                  <h3 id="drawer-title" className="font-serif font-bold text-[20px] text-[var(--ink-primary)]">
                    Policy: {selectedPolicyId}
                  </h3>
                </div>

                <button
                  type="button"
                  onClick={() => setSelectedPolicyId(null)}
                  className="w-8 h-8 flex items-center justify-center border border-[var(--border-ledger)] bg-white hover:bg-stone-100 text-[14px]"
                  aria-label="Close drawer"
                >
                  &times;
                </button>
              </div>

              {isDetailLoading && (
                <div className="p-12 text-center text-[var(--ink-secondary)] text-[13px] animate-pulse">
                  Loading locked policy terms and instalment schedule...
                </div>
              )}

              {policyDetail && (
                <div className="space-y-6 text-[13px]">
                  {/* Holding & Risk Summary */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div className="p-3 bg-white border border-[var(--border-ledger)]">
                      <span className="text-[10px] uppercase font-medium text-[var(--ink-tertiary)] block">Area Unit</span>
                      <span className="font-medium text-[13px] text-[var(--ink-primary)]">
                        {policyDetail.district} ({policyDetail.crop})
                      </span>
                    </div>

                    <div className="p-3 bg-white border border-[var(--border-ledger)]">
                      <span className="text-[10px] uppercase font-medium text-[var(--ink-tertiary)] block">Holding Area</span>
                      <span className="font-mono text-[13px] font-bold text-[var(--ink-primary)]">
                        {policyDetail.area_acres} Acres
                      </span>
                    </div>

                    <div className="p-3 bg-white border border-[var(--border-ledger)]">
                      <span className="text-[10px] uppercase font-medium text-[var(--ink-tertiary)] block">Sum Insured</span>
                      <span className="font-mono text-[13px] font-bold text-[var(--ink-primary)]">
                        {formatCurrencyPaisa(policyDetail.total_sum_insured_inr ?? 0)}
                      </span>
                    </div>

                    <div className="p-3 bg-white border border-[var(--border-ledger)]">
                      <span className="text-[10px] uppercase font-medium text-[var(--ink-tertiary)] block">Assigned Tier</span>
                      <span
                        className={`text-[12px] font-semibold px-1.5 py-0.5 rounded-xs border inline-block mt-0.5 ${
                          policyDetail.risk_tier === 1
                            ? 'bg-emerald-50 text-emerald-800 border-emerald-300'
                            : policyDetail.risk_tier === 2
                            ? 'bg-amber-50 text-[var(--accent-ochre-dark)] border-amber-300'
                            : 'bg-red-50 text-[var(--hazard-critical)] border-red-300'
                        }`}
                      >
                        Tier {policyDetail.risk_tier}: {policyDetail.risk_tier_label}
                      </span>
                    </div>
                  </div>

                  {/* High/Elevated Tier Advisory Link (Requirement 5) */}
                  {policyDetail.risk_tier >= 2 && (
                    <div className="p-3.5 bg-amber-50/70 border border-amber-300 text-[12px] text-amber-900 flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <strong className="block">Attached Extension Advisory:</strong>
                        <span>Holdings under elevated hazard are linked to real-time agronomic guidance.</span>
                      </div>
                      <Link
                        to={`/advisory/${encodeURIComponent(policyDetail.district)}/${encodeURIComponent(policyDetail.crop)}`}
                        className="py-1.5 px-3 bg-amber-800 hover:bg-amber-900 text-white font-medium text-[12px] rounded-xs transition-colors"
                      >
                        View Sourced Advisory for {policyDetail.district} {policyDetail.crop} &rarr;
                      </Link>
                    </div>
                  )}

                  {/* Inception Actuarial Quote Breakdown */}
                  {policyDetail.quote_details && (
                    <div className="p-4 bg-white border border-[var(--border-ledger)] space-y-3">
                      <h4 className="font-serif font-bold text-[14px] text-[var(--ink-primary)]">
                        Locked Inception Survival Quote ({policyDetail.quote_id})
                      </h4>
                      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-[12px]">
                        <div>
                          <span className="text-[var(--ink-tertiary)] block">Observed CPC ONI:</span>
                          <span className="font-mono font-bold text-[var(--ink-primary)]">
                            +{policyDetail.quote_details.observed_oni_at_inception} &deg;C ({policyDetail.quote_details.oni_period_source})
                          </span>
                        </div>
                        <div>
                          <span className="text-[var(--ink-tertiary)] block">Model Claim Probability:</span>
                          <span className="font-mono font-bold text-[var(--ink-primary)]">
                            {policyDetail.quote_details.claim_prob_point_pct}%
                          </span>
                        </div>
                        <div>
                          <span className="text-[var(--ink-tertiary)] block">80% Uncertainty Band:</span>
                          <span className="font-mono text-[var(--ink-secondary)]">
                            [{policyDetail.quote_details.claim_prob_parameter_uncertainty_interval?.[0]}%,{' '}
                            {policyDetail.quote_details.claim_prob_parameter_uncertainty_interval?.[1]}%]
                          </span>
                        </div>
                        <div>
                          <span className="text-[var(--ink-tertiary)] block">Expected Loss (Severity 60%):</span>
                          <span className="font-mono font-bold text-[var(--ink-primary)]">
                            {formatCurrencyPaisa(policyDetail.quote_details.expected_loss_inr)}
                          </span>
                        </div>
                        <div>
                          <span className="text-[var(--ink-tertiary)] block">Gross Commercial Premium:</span>
                          <span className="font-mono font-bold text-[var(--ink-primary)]">
                            {formatCurrencyPaisa(policyDetail.gross_premium_inr ?? 0)}
                          </span>
                        </div>
                        <div>
                          <span className="text-[var(--ink-tertiary)] block">Farmer Cap Binding:</span>
                          <span className="font-medium text-[var(--ink-primary)]">
                            {policyDetail.quote_details.farmer_cap_bound ? 'Bound at ₹200.00/ac' : 'Uncapped'}
                          </span>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Multi-Party Funding Split */}
                  {policyDetail.funding && (
                    <div className="p-4 bg-white border border-[var(--border-ledger)] space-y-3">
                      <h4 className="font-serif font-bold text-[14px] text-[var(--ink-primary)]">
                        Multi-Party Premium Allocation
                      </h4>

                      <div className="h-6 w-full bg-stone-200 rounded-xs flex overflow-hidden border border-[var(--border-ledger)] text-[10px] font-mono font-bold text-white select-none">
                        <div style={{ width: `${policyDetail.funding.govt_pct}%` }} className="bg-stone-700 flex items-center justify-center px-1">
                          Govt {policyDetail.funding.govt_pct}%
                        </div>
                        <div style={{ width: `${policyDetail.funding.csr_pct}%` }} className="bg-amber-700 flex items-center justify-center px-1">
                          CSR {policyDetail.funding.csr_pct}%
                        </div>
                        <div style={{ width: `${policyDetail.funding.farmer_pct}%` }} className="bg-emerald-700 flex items-center justify-center px-1">
                          {policyDetail.funding.farmer_pct}%
                        </div>
                      </div>

                      <div className="grid grid-cols-3 gap-2 pt-1 text-[12px]">
                        <div className="p-2 bg-stone-50 border border-[var(--border-ledger)]">
                          <span className="text-[10px] uppercase text-[var(--ink-tertiary)] block">Govt Subsidy:</span>
                          <span className="font-mono font-bold text-[var(--ink-primary)] block">
                            {formatCurrencyPaisa(policyDetail.funding.govt_inr)}
                          </span>
                          <span className="text-[10px] text-[var(--ink-secondary)]">{policyDetail.funding.govt_pct}%</span>
                        </div>
                        <div className="p-2 bg-amber-50/50 border border-amber-200">
                          <span className="text-[10px] uppercase text-amber-900 block">Sponsor:</span>
                          <span className="font-mono font-bold text-amber-900 block">
                            {formatCurrencyPaisa(policyDetail.funding.csr_inr)}
                          </span>
                          <span className="text-[10px] text-amber-800">{policyDetail.funding.csr_pct}%</span>
                        </div>
                        <div className="p-2 bg-emerald-50/50 border border-emerald-200">
                          <span className="text-[10px] uppercase text-emerald-900 block">Farmer Net:</span>
                          <span className="font-mono font-bold text-emerald-900 block">
                            {formatCurrencyPaisa(policyDetail.funding.farmer_inr)}
                          </span>
                          <span className="text-[10px] text-emerald-800">{policyDetail.funding.farmer_pct}%</span>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* Amortised Instalment Schedule Table */}
                  {policyDetail.instalment_schedule && policyDetail.instalment_schedule.length > 0 && (
                    <div className="space-y-2">
                      <h4 className="font-serif font-bold text-[14px] text-[var(--ink-primary)]">
                        Premium Financing Instalment Schedule
                      </h4>
                      <div className="overflow-x-auto border border-[var(--border-ledger)]">
                        <table className="w-full text-[11px] tabular-nums divide-y divide-[var(--border-ledger)] text-left">
                          <thead className="bg-[var(--bg-subtle)] text-[10px] uppercase text-[var(--ink-tertiary)]">
                            <tr>
                              <th className="py-1.5 px-2.5">No.</th>
                              <th className="py-1.5 px-2.5">Due Window</th>
                              <th className="py-1.5 px-2.5 text-right">Principal</th>
                              <th className="py-1.5 px-2.5 text-right">Interest</th>
                              <th className="py-1.5 px-2.5 text-right">Payment</th>
                              <th className="py-1.5 px-2.5 text-right">Closing Bal</th>
                              <th className="py-1.5 px-2 text-center">Status</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[var(--border-ledger)] font-mono">
                            {policyDetail.instalment_schedule.map((row) => (
                              <tr key={row.instalment_no} className="hover:bg-stone-50">
                                <td className="py-1.5 px-2.5 font-sans font-medium">#{row.instalment_no}</td>
                                <td className="py-1.5 px-2.5 font-sans">{row.due_month}</td>
                                <td className="py-1.5 px-2.5 text-right">{formatCurrencyPaisa(row.principal_inr)}</td>
                                <td className="py-1.5 px-2.5 text-right text-[var(--ink-tertiary)]">{formatCurrencyPaisa(row.interest_inr)}</td>
                                <td className="py-1.5 px-2.5 text-right font-bold text-[var(--ink-primary)]">{formatCurrencyPaisa(row.amount_inr)}</td>
                                <td className="py-1.5 px-2.5 text-right">{formatCurrencyPaisa(row.closing_balance_inr)}</td>
                                <td className="py-1.5 px-2 text-center font-sans">
                                  <span className="px-1.5 py-0.5 bg-stone-100 text-stone-700 rounded-xs">
                                    {row.status}
                                  </span>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  )}

                  {/* Simulated Harvest Outcomes Card */}
                  <div className="p-4 bg-[var(--bg-subtle)] border border-[var(--border-ledger)] space-y-3">
                    <div className="flex items-center justify-between">
                      <h4 className="font-serif font-bold text-[14px] text-[var(--ink-primary)]">
                        Stochastic Harvest Outcome Simulation
                      </h4>
                      <button
                        type="button"
                        onClick={() => simulateSingleMutation.mutate(policyDetail.policy_id)}
                        disabled={simulateSingleMutation.isPending}
                        className="py-1 px-3 bg-amber-800 hover:bg-amber-900 text-white font-medium text-[11px] rounded-xs disabled:opacity-50"
                      >
                        {simulateSingleMutation.isPending ? 'Simulating Draw...' : 'Simulate Single Draw'}
                      </button>
                    </div>

                    {policyDetail.simulated_outcomes && policyDetail.simulated_outcomes.length > 0 ? (
                      <div className="space-y-2">
                        {policyDetail.simulated_outcomes.map((out) => (
                          <div key={out.outcome_id} className="p-3 bg-white border border-[var(--border-ledger)] text-[12px] space-y-1">
                            <div className="flex items-center justify-between font-mono text-[11px] text-[var(--ink-tertiary)]">
                              <span>Outcome ID: {out.outcome_id}</span>
                              <span>DGP v{out.dgp_version}</span>
                            </div>
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-[13px]">
                                Event Status:{' '}
                                {out.event_triggered ? (
                                  <strong className="text-[var(--hazard-critical)] font-bold">
                                    Claim Triggered (Day {out.trigger_day_since_sowing})
                                  </strong>
                                ) : (
                                  <strong className="text-emerald-800 font-bold">
                                    Harvest Reached (No Claim)
                                  </strong>
                                )}
                              </span>
                              {out.event_triggered && (
                                <span className="font-mono font-bold text-[var(--hazard-critical)] text-[14px]">
                                  Payout: {formatCurrencyPaisa(out.simulated_claim_inr)}
                                </span>
                              )}
                            </div>
                            {out.failure_stage && (
                              <p className="text-[11px] text-[var(--ink-secondary)]">
                                Failure Stage: <strong>{out.failure_stage}</strong> (Assumed Yield Loss: {out.simulated_yield_loss_pct}%)
                              </p>
                            )}
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-[12px] text-[var(--ink-tertiary)] italic">
                        No outcome recorded yet for this contract. Click &ldquo;Simulate Single Draw&rdquo; or run &ldquo;Simulate Season Outcomes&rdquo;.
                      </p>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
};
