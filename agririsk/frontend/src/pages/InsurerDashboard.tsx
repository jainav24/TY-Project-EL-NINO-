import React, { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { NavLink, Link } from 'react-router-dom';
import {
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip as RechartsTooltip,
  ResponsiveContainer,
  Area,
  ComposedChart,
} from 'recharts';

import { AppShell } from '../components/AppShell';
import { SectionHeading } from '../components/SectionHeading';
import { StatFigure } from '../components/StatFigure';
import { SkeletonLoader } from '../components/SkeletonLoader';
import { EmptyState } from '../components/EmptyState';
import { ErrorState } from '../components/ErrorState';
import { DataTag } from '../components/DataTag';
import { fetchPortfolioRisk, postWhatIf, fetchRegisterSummary } from '../lib/api';
import { formatCrore, formatCurrencyPaisa, formatLakh, formatNumber, formatPercent, formatRatio } from '../lib/formatters';

type SortField = 'rank' | 'district' | 'current_enso_expected_claims' | 'hazard_multiplier' | 'total_sum_insured_lakh';
type SortOrder = 'asc' | 'desc';

export const InsurerDashboard: React.FC = () => {
  // Query param state override (?state=loading|empty|error)
  const queryParams = new URLSearchParams(window.location.search);
  const paramState = queryParams.get('state') as 'loading' | 'empty' | 'error' | null;

  const [simulatedState, setSimulatedState] = useState<'default' | 'loading' | 'empty' | 'error'>(
    paramState || 'default'
  );

  // Filters & Controls
  const [portfolioSource, setPortfolioSource] = useState<'benchmark' | 'register'>(
    queryParams.get('source') === 'register' ? 'register' : 'benchmark'
  );
  const [selectedSeason, setSelectedSeason] = useState<'Kharif' | 'Rabi'>('Kharif');
  const [districtFilter, setDistrictFilter] = useState<string>('All');
  const [sortField, setSortField] = useState<SortField>('current_enso_expected_claims');
  const [sortOrder, setSortOrder] = useState<SortOrder>('desc');
  const [showKMDataTable, setShowKMDataTable] = useState<boolean>(false);

  // 1. Load Portfolio Risk Data (Benchmark)
  const {
    data: portfolioData,
    isLoading: isPortfolioLoading,
    isError: isPortfolioError,
    refetch: refetchPortfolio,
  } = useQuery({
    queryKey: ['portfolioRisk', selectedSeason],
    queryFn: () => fetchPortfolioRisk(selectedSeason, 'Maharashtra'),
    staleTime: 60000,
  });

  // 2. Load What-If Reserve Scenarios for the whole portfolio (consistent with executive summary)
  const {
    data: whatIfData,
    isLoading: isWhatIfLoading,
    isError: isWhatIfError,
    refetch: refetchWhatIf,
  } = useQuery({
    queryKey: ['whatIfReserve', selectedSeason, portfolioData?.total_portfolio_units],
    queryFn: () =>
      postWhatIf({
        district: 'Akola',
        crop: selectedSeason === 'Kharif' ? 'Soybean' : 'Wheat',
        scenario: 'moderate',
        portfolio_size: portfolioData?.total_portfolio_units || (selectedSeason === 'Kharif' ? 1564 : 1020),
        sum_insured_inr: (portfolioData?.total_sum_insured_crore || 109.43) * 10000000,
      }),
    enabled: !!portfolioData,
    staleTime: 60000,
  });

  // 3. Load Register Summary Data (Aggregated from SQLite Ledger)
  const {
    data: registerData,
    isLoading: isRegisterLoading,
    isError: isRegisterError,
    refetch: refetchRegister,
  } = useQuery({
    queryKey: ['registerSummary'],
    queryFn: fetchRegisterSummary,
    staleTime: 30000,
  });

  // Handle Simulated State Overrides
  const isLoading = simulatedState === 'loading' || (simulatedState === 'default' && (isPortfolioLoading || isWhatIfLoading));
  const isError = simulatedState === 'error' || (simulatedState === 'default' && (isPortfolioError || isWhatIfError));

  // Sort & Filter Table Records
  const filteredRankings = useMemo(() => {
    if (simulatedState === 'empty' || !portfolioData?.district_rankings) {
      return [];
    }
    let list = [...portfolioData.district_rankings];
    if (districtFilter !== 'All') {
      list = list.filter((r) => r.district.toLowerCase() === districtFilter.toLowerCase());
    }
    list.sort((a, b) => {
      let aVal = a[sortField];
      let bVal = b[sortField];
      if (typeof aVal === 'string') {
        return sortOrder === 'asc' ? aVal.localeCompare(bVal as string) : (bVal as string).localeCompare(aVal);
      }
      return sortOrder === 'asc' ? (aVal as number) - (bVal as number) : (bVal as number) - (aVal as number);
    });
    return list;
  }, [portfolioData, districtFilter, sortField, sortOrder, simulatedState]);

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc');
    } else {
      setSortField(field);
      setSortOrder('desc');
    }
  };

  // Synthetic Kaplan-Meier Data for Recharts with direct line labels & distinct styles
  const kmCurveData = useMemo(() => {
    const points = [];
    for (let day = 0; day <= 150; day += 10) {
      // Weibull survival: S(t) = exp(-lambda * t^rho * exp(beta * ONI))
      const sNeutral = Math.exp(-0.00015 * Math.pow(day, 1.4) * 1.0);
      const sNino = Math.exp(-0.00015 * Math.pow(day, 1.4) * 1.55);
      const sNina = Math.exp(-0.00015 * Math.pow(day, 1.4) * 0.75);


      points.push({
        day,
        sNeutral: Number(sNeutral.toFixed(4)),
        sNeutralCiLow: Number(Math.max(0, sNeutral - 0.025).toFixed(4)),
        sNeutralCiUp: Number(Math.min(1, sNeutral + 0.025).toFixed(4)),
        sNino: Number(sNino.toFixed(4)),
        sNinoCiLow: Number(Math.max(0, sNino - 0.035).toFixed(4)),
        sNinoCiUp: Number(Math.min(1, sNino + 0.035).toFixed(4)),
        sNina: Number(sNina.toFixed(4)),
        sNinaCiLow: Number(Math.max(0, sNina - 0.02).toFixed(4)),
        sNinaCiUp: Number(Math.min(1, sNina + 0.02).toFixed(4)),
      });
    }
    return points;
  }, []);

  // Small-Multiples: Crops filtered to selected season with dynamic title
  const cropsSmallMultiples = useMemo(() => {
    if (selectedSeason === 'Rabi') {
      return [
        { name: 'Gram', seasonDays: 110, betaCrop: -0.15, baseRisk: '8.4%', ninoRisk: '12.6%' },
        { name: 'Wheat', seasonDays: 120, betaCrop: -0.10, baseRisk: '8.9%', ninoRisk: '13.2%' },
        { name: 'Jowar', seasonDays: 115, betaCrop: -0.30, baseRisk: '7.8%', ninoRisk: '11.4%' },
      ];
    }
    return [
      { name: 'Soybean', seasonDays: 105, betaCrop: 0.0, baseRisk: '9.6%', ninoRisk: '14.2%' },
      { name: 'Cotton', seasonDays: 165, betaCrop: 0.15, baseRisk: '17.4%', ninoRisk: '24.1%' },
      { name: 'Pigeon Pea', seasonDays: 160, betaCrop: -0.10, baseRisk: '16.8%', ninoRisk: '22.9%' },
      { name: 'Jowar', seasonDays: 115, betaCrop: -0.30, baseRisk: '10.9%', ninoRisk: '15.1%' },
      { name: 'Rice', seasonDays: 135, betaCrop: 0.20, baseRisk: '13.4%', ninoRisk: '19.8%' },
    ];
  }, [selectedSeason]);

  return (
    <AppShell
      ensoPhase={portfolioData?.current_enso_phase}
      oniAnomaly={portfolioData?.current_oni_anomaly}
      season={`${selectedSeason} 2024`}
      modelVersion={portfolioData?.model_version || '0.1.0'}
      simulatedState={simulatedState}
      onStateChange={setSimulatedState}
    >
      {/* 1. Page Header & Season Toggle */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-4">
        <div>
          <h1 className="text-[22px] font-bold font-serif text-[var(--ink-primary)] tracking-tight">
            Data Analysis &amp; Scenario Lab
          </h1>
          <p className="text-[13px] text-[var(--ink-secondary)] mt-0.5">
            Area-yield risk assessment under Pacific SST anomalies for 12 notified districts in Maharashtra.
          </p>
        </div>

        {/* Season Selector */}
        <div className="flex items-center gap-1 border border-[var(--border-strong)] p-0.5 bg-white rounded-xs">
          <button
            type="button"
            onClick={() => setSelectedSeason('Kharif')}
            className={`px-3 py-1 text-[12px] font-medium transition-colors ${
              selectedSeason === 'Kharif'
                ? 'bg-[var(--accent-ochre)] text-white'
                : 'text-[var(--ink-secondary)] hover:bg-stone-100'
            }`}
          >
            Kharif (Monsoon)
          </button>
          <button
            type="button"
            onClick={() => setSelectedSeason('Rabi')}
            className={`px-3 py-1 text-[12px] font-medium transition-colors ${
              selectedSeason === 'Rabi'
                ? 'bg-[var(--accent-ochre)] text-white'
                : 'text-[var(--ink-secondary)] hover:bg-stone-100'
            }`}
          >
            Rabi (Post-Monsoon)
          </button>
        </div>
      </div>

      {/* Sub-Tab Navigation Strip & Portfolio Source Toggle */}
      <div className="flex flex-wrap items-center justify-between border-b border-[var(--border-ledger)] bg-[var(--bg-surface)] px-2 mb-6 text-[13px] gap-2">
        <div className="flex">
          <NavLink
            to="/analysis"
            end
            className={({ isActive }) =>
              `py-2 px-4 border-b-2 transition-colors ${
                isActive
                  ? 'border-[var(--ink-primary)] text-[var(--ink-primary)] font-bold'
                  : 'border-transparent text-[var(--ink-secondary)] font-normal hover:text-[var(--ink-primary)]'
              }`
            }
          >
            Portfolio Hazard Overview
          </NavLink>
          <NavLink
            to="/analysis/scenarios"
            className={({ isActive }) =>
              `py-2 px-4 border-b-2 transition-colors ${
                isActive
                  ? 'border-[var(--ink-primary)] text-[var(--ink-primary)] font-bold'
                  : 'border-transparent text-[var(--ink-secondary)] font-normal hover:text-[var(--ink-primary)]'
              }`
            }
          >
            Scenario Lab (Climate Stress Tests)
          </NavLink>
        </div>

        {/* Source Toggle: Notified Area Benchmark vs Register */}
        <div className="flex items-center gap-1.5 py-1">
          <span className="text-[11px] uppercase font-mono text-[var(--ink-tertiary)] mr-1">Portfolio:</span>
          <button
            type="button"
            onClick={() => setPortfolioSource('benchmark')}
            className={`px-2.5 py-1 text-[11px] font-medium rounded-xs border transition-colors ${
              portfolioSource === 'benchmark'
                ? 'bg-[var(--ink-primary)] text-white border-[var(--ink-primary)] font-bold'
                : 'bg-white text-[var(--ink-secondary)] border-[var(--border-ledger)] hover:bg-stone-100'
            }`}
          >
            Benchmark Cohort (1,564 Units)
          </button>
          <button
            type="button"
            onClick={() => setPortfolioSource('register')}
            className={`px-2.5 py-1 text-[11px] font-medium rounded-xs border transition-colors ${
              portfolioSource === 'register'
                ? 'bg-amber-800 text-white border-amber-800 font-bold'
                : 'bg-white text-[var(--ink-secondary)] border-[var(--border-ledger)] hover:bg-stone-100'
            }`}
          >
            Portfolio from Register ({registerData?.total_portfolio_units ?? 0} Policies)
          </button>
        </div>
      </div>

      {/* State Renderers */}
      {isLoading || (portfolioSource === 'register' && isRegisterLoading) ? (
        <SkeletonLoader />
      ) : isError || (portfolioSource === 'register' && isRegisterError) ? (
        <ErrorState
          onRetry={() => {
            setSimulatedState('default');
            refetchPortfolio();
            refetchWhatIf();
            refetchRegister();
          }}
        />
      ) : portfolioSource === 'register' ? (
        /* REGISTER PORTFOLIO VIEW */
        registerData?.is_empty ? (
          <div className="bg-white p-12 border border-[var(--border-ledger)] text-center space-y-3">
            <div className="font-serif font-bold text-[18px] text-[var(--ink-primary)]">
              No Policies Registered in Ledger
            </div>
            <p className="text-[13px] text-[var(--ink-secondary)] max-w-md mx-auto leading-relaxed">
              The register portfolio view aggregates policies bound in the ledger. No active insurance policies have been registered yet.
            </p>
            <Link
              to="/apply"
              className="inline-block mt-2 py-2.5 px-6 bg-[var(--ink-primary)] text-white text-[13px] font-medium rounded-xs hover:bg-stone-800 transition-colors"
            >
              Open Apply &amp; Quote to Issue Cover &rarr;
            </Link>
          </div>
        ) : (
          <div className="space-y-8">
            {/* 1. Register Executive Stat Strip */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <StatFigure
                label="Registered Policies"
                value={formatNumber(registerData?.total_portfolio_units || 0)}
                subValue="Active Units in SQLite"
                isSimulated
              />
              <StatFigure
                label="Portfolio Sum Insured"
                value={formatCrore(registerData?.total_sum_insured_crore || 0, 4)}
                subValue={formatCurrencyPaisa(registerData?.total_sum_insured_inr || 0)}
                isAssumption
                assumptionNote="Direct aggregate of sum insured from registered policy contracts."
              />
              <StatFigure
                label="Baseline Expected Claims"
                value={formatNumber(registerData?.total_baseline_claims || 0, 2)}
                subValue="Neutral Baseline"
                isSimulated
              />
              <StatFigure
                label="Projected Claims (Current ENSO)"
                value={formatNumber(registerData?.total_current_claims || 0, 2)}
                subValue="Observed ENSO Rating"
                isSimulated
                delta={{
                  text: `+${registerData?.overall_claim_surge_pct || 0}% vs Neutral`,
                  isAdverse: (registerData?.overall_claim_surge_pct || 0) > 0,
                }}
              />
            </div>

            {/* 2. Funding Summary Panel (Requirement 4) */}
            <div className="bg-white p-5 border border-[var(--border-ledger)] space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-ledger)] pb-3">
                <div>
                  <h3 className="font-serif font-bold text-[15px] text-[var(--ink-primary)]">
                    Register Multi-Party Premium Funding Architecture
                  </h3>
                  <p className="text-[12px] text-[var(--ink-secondary)] mt-0.5">
                    Sponsor contributions are a proposed model, not an existing scheme. Shares sum strictly to 100.0%.
                  </p>
                </div>
                <span className="text-[11px] font-mono text-emerald-900 bg-emerald-50 px-2 py-0.5 border border-emerald-200 rounded-xs">
                  {registerData?.funding.farmer_capped ? 'Statutory Farmer Cap Bound' : 'Standard 5% Remainder'}
                </span>
              </div>

              {/* Stacked Bar */}
              <div
                role="img"
                aria-label={`Funding split: Govt ${registerData?.funding.govt_pct}%, Sponsor ${registerData?.funding.csr_pct}%, Farmer ${registerData?.funding.farmer_pct}%`}
                className="h-7 w-full bg-stone-200 rounded-xs flex overflow-hidden border border-[var(--border-ledger)] text-[11px] font-mono font-bold text-white select-none"
              >
                <div
                  style={{ width: `${registerData?.funding.govt_pct || 67}%` }}
                  className="bg-stone-700 flex items-center justify-center px-1 overflow-hidden"
                  title={`Govt: ${formatCurrencyPaisa(registerData?.funding.govt_inr || 0)}`}
                >
                  <span className="truncate">Govt {registerData?.funding.govt_pct}%</span>
                </div>
                <div
                  style={{ width: `${registerData?.funding.csr_pct || 30}%` }}
                  className="bg-amber-700 flex items-center justify-center px-1 overflow-hidden"
                  title={`Sponsor: ${formatCurrencyPaisa(registerData?.funding.csr_inr || 0)}`}
                >
                  <span className="truncate">CSR {registerData?.funding.csr_pct}%</span>
                </div>
                <div
                  style={{ width: `${registerData?.funding.farmer_pct || 3}%` }}
                  className="bg-emerald-700 flex items-center justify-center px-1 overflow-hidden"
                  title={`Farmer: ${formatCurrencyPaisa(registerData?.funding.farmer_inr || 0)}`}
                >
                  <span className="truncate">{registerData?.funding.farmer_pct}%</span>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 text-[12px]">
                <div className="p-3 bg-[var(--bg-subtle)] border border-[var(--border-ledger)]">
                  <span className="text-[10px] uppercase font-medium text-[var(--ink-tertiary)] block">Total Premium:</span>
                  <span className="text-[16px] font-bold font-mono text-[var(--ink-primary)]">
                    {formatCurrencyPaisa(registerData?.funding.total_premium_inr || 0)}
                  </span>
                  <span className="text-[11px] text-[var(--ink-secondary)] block">100.0% actuarial premium</span>
                </div>
                <div className="p-3 bg-stone-50 border border-[var(--border-ledger)]">
                  <span className="text-[10px] uppercase font-medium text-[var(--ink-tertiary)] block">Government Subsidy:</span>
                  <span className="text-[16px] font-bold font-mono text-[var(--ink-primary)]">
                    {formatCurrencyPaisa(registerData?.funding.govt_inr || 0)}
                  </span>
                  <span className="text-[11px] text-[var(--ink-secondary)] block">{registerData?.funding.govt_pct}% share</span>
                </div>
                <div className="p-3 bg-amber-50/50 border border-amber-200">
                  <span className="text-[10px] uppercase font-medium text-amber-900 block">Sponsor Contribution:</span>
                  <span className="text-[16px] font-bold font-mono text-amber-900">
                    {formatCurrencyPaisa(registerData?.funding.csr_inr || 0)}
                  </span>
                  <span className="text-[11px] text-amber-800 block">{registerData?.funding.csr_pct}% share</span>
                </div>
                <div className="p-3 bg-emerald-50/50 border border-emerald-200">
                  <span className="text-[10px] uppercase font-medium text-emerald-900 block">Farmer Net Payment:</span>
                  <span className="text-[16px] font-bold font-mono text-emerald-900">
                    {formatCurrencyPaisa(registerData?.funding.farmer_inr || 0)}
                  </span>
                  <span className="text-[11px] text-emerald-800 block">{registerData?.funding.farmer_pct}% share</span>
                </div>
              </div>
            </div>

            {/* 3. Reserve Estimate with 80% Band & 30-Day Windows */}
            <div className="bg-white p-5 border border-[var(--border-ledger)] space-y-6">
              <SectionHeading
                title="Register Liquidity Reserve &amp; Claim Timing Schedule"
                subtitle="Aggregated reserving requirements for registered policies compared against the historical 7.5% naive baseline."
                metaSlot={<DataTag isSimulated />}
              />

              <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-start">
                {/* Left: Reserve Requirement Comparison */}
                <div className="md:col-span-5 space-y-4 pr-0 md:pr-4 border-b md:border-b-0 md:border-r border-[var(--border-ledger)] pb-4 md:pb-0">
                  <div className="flex justify-between items-baseline">
                    <div>
                      <span className="text-[11px] font-medium uppercase tracking-wider text-[var(--ink-tertiary)]">
                        Model Liquidity Reserve
                      </span>
                      <div className="text-[24px] font-bold text-[var(--ink-primary)] font-mono tabular-nums mt-0.5">
                        {formatCrore(registerData?.reserve_requirement.point_estimate_crore || 0, 4)}
                      </div>
                      <span className="text-[11px] text-[var(--ink-secondary)]">
                        ({formatCurrencyPaisa((registerData?.reserve_requirement.point_estimate_crore || 0) * 10000000)})
                      </span>
                    </div>
                    <div className="text-right">
                      <span className="text-[11px] uppercase font-mono text-[var(--ink-tertiary)]">80% Uncertainty Band</span>
                      <div className="text-[12px] font-medium text-[var(--ink-secondary)] font-mono tabular-nums">
                        {formatCrore(registerData?.reserve_requirement.ci_80_lower_crore || 0, 4)} –{' '}
                        {formatCrore(registerData?.reserve_requirement.ci_80_upper_crore || 0, 4)}
                      </div>
                    </div>
                  </div>

                  {/* Reserving Shortfall Banner */}
                  {(() => {
                    const naiveCrore = registerData?.naive_baseline_comparison?.naive_baseline_reserve_crore ?? 0;
                    const modelCrore = registerData?.reserve_requirement?.point_estimate_crore ?? 0;
                    const gap = modelCrore - naiveCrore;

                    if (gap <= 0) {
                      return (
                        <div className="p-3 bg-emerald-50 border border-emerald-200 text-[12px] text-emerald-900">
                          <strong>Reserve Sufficiency:</strong> Model reserve is within historical naive baseline ({formatCrore(naiveCrore, 4)}). No shortfall.
                        </div>
                      );
                    }
                    return (
                      <div className="p-3 bg-red-50/70 border border-red-200 text-[12px] text-[var(--hazard-critical)] space-y-1">
                        <strong>Naive Reserving Shortfall:</strong> Historical static average ({formatCrore(naiveCrore, 4)}) under-reserves by{' '}
                        <span className="font-semibold tabular-nums">{formatCrore(gap, 4)}</span>.
                        <p className="text-[11px] text-[var(--ink-secondary)]">
                          Model survival pricing reflects active Pacific anomaly hazard.
                        </p>
                      </div>
                    );
                  })()}
                </div>

                {/* Right: 30-Day Window Schedule Table */}
                <div className="md:col-span-7 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="text-[13px] font-semibold text-[var(--ink-primary)] uppercase tracking-wide">
                      Expected Claim Triggers Per 30-Day Window
                    </h4>
                    <span className="text-[11px] font-mono text-amber-800 bg-amber-50 px-2 py-0.5 border border-amber-200 rounded-xs">
                      {registerData?.total_current_claims.toFixed(2)} total claims across {registerData?.total_portfolio_units} units
                    </span>
                  </div>

                  <div className="overflow-x-auto border border-[var(--border-ledger)]">
                    <table className="w-full text-left text-[12px] tabular-nums">
                      <thead className="bg-[var(--bg-subtle)] border-b border-[var(--border-ledger)] text-[11px] uppercase text-[var(--ink-tertiary)]">
                        <tr>
                          <th className="py-2 px-3">Crop Stage Window</th>
                          <th className="py-2 px-3 text-right">Expected Claims</th>
                          <th className="py-2 px-3 text-right">Required Liquidity</th>
                          <th className="py-2 px-3 text-right">Hazard Share</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[var(--border-ledger)] font-mono">
                        {registerData?.temporal_windows.map((w) => (
                          <tr key={w.window_days} className="hover:bg-stone-50">
                            <td className="py-2 px-3 font-sans font-medium text-[var(--ink-primary)]">
                              {w.window_days}
                            </td>
                            <td className="py-2 px-3 text-right">
                              {w.expected_claims.toFixed(2)} units
                            </td>
                            <td className="py-2 px-3 text-right font-bold text-[var(--ink-primary)]">
                              {formatLakh(w.expected_payout_lakh)}
                            </td>
                            <td className="py-2 px-3 text-right text-[var(--ink-secondary)]">
                              {formatPercent(
                                registerData.total_current_claims > 0
                                  ? (w.expected_claims / registerData.total_current_claims) * 100
                                  : 0,
                                1
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </div>

            {/* 4. District Hazard Table (From Register) */}
            {registerData?.district_rankings && registerData.district_rankings.length > 0 && (
              <div className="bg-white p-5 border border-[var(--border-ledger)] space-y-3">
                <SectionHeading
                  title="Registered Units by Notified District"
                  subtitle="Risk profile and sum insured exposure of contracts currently in ledger."
                  metaSlot={<DataTag isSimulated />}
                />

                <div className="overflow-x-auto border border-[var(--border-ledger)]">
                  <table className="w-full text-[12px] tabular-nums divide-y divide-[var(--border-ledger)] text-left">
                    <thead className="bg-[var(--bg-subtle)] text-[11px] uppercase text-[var(--ink-tertiary)] font-semibold">
                      <tr>
                        <th className="py-2 px-3">Rank</th>
                        <th className="py-2 px-3">District</th>
                        <th className="py-2 px-3 text-right">Policies</th>
                        <th className="py-2 px-3 text-right">Sum Insured</th>
                        <th className="py-2 px-3 text-right">Hazard Multiplier</th>
                        <th className="py-2 px-3 text-right">Expected Claims</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-ledger)] font-mono">
                      {registerData.district_rankings.map((r) => (
                        <tr key={r.district} className="hover:bg-stone-50">
                          <td className="py-2 px-3 text-[var(--ink-tertiary)]">{r.rank}</td>
                          <td className="py-2 px-3 font-sans font-medium text-[var(--ink-primary)]">{r.district}</td>
                          <td className="py-2 px-3 text-right">{r.total_insured_units}</td>
                          <td className="py-2 px-3 text-right">{formatLakh(r.total_sum_insured_lakh)}</td>
                          <td className="py-2 px-3 text-right">
                            <span className="font-semibold text-amber-900 bg-amber-50 px-1 py-0.5 rounded-xs">
                              {formatRatio(r.hazard_multiplier)}
                            </span>
                          </td>
                          <td className="py-2 px-3 text-right font-bold text-[var(--ink-primary)]">
                            {r.current_enso_expected_claims.toFixed(2)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )
      ) : (
        /* PORTFOLIO OVERVIEW (BENCHMARK) */
        <div className="space-y-8">
          {/* 2. Executive Stat Strip */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <StatFigure
              label="Notified Insurance Units"
              value={formatNumber(portfolioData?.total_portfolio_units || 1564)}
              subValue="Area Units"
              isAssumption
              assumptionNote="Sum total of notified district-crop units in portfolio."
            />
            <StatFigure
              label="Portfolio Sum Insured"
              value={formatCrore(portfolioData?.total_sum_insured_crore || 967.71)}
              subValue={`₹${formatNumber(Math.round((portfolioData?.total_sum_insured_crore || 967.71) * 100))} L`}
              isAssumption
              assumptionNote="Sum insured is an empirical policy input assumption from notified area norms."
            />
            <StatFigure
              label="Baseline Expected Claims"
              value={formatNumber(portfolioData?.total_baseline_claims || 6.9, 1)}
              subValue="Neutral Baseline"
              isSimulated
            />
            <StatFigure
              label="Projected Claims (Current ENSO)"
              value={formatNumber(portfolioData?.total_current_claims || 10.9, 1)}
              subValue="Observed ENSO"
              isSimulated
              delta={{
                text: `+${portfolioData?.overall_claim_surge_pct || 57.9}% vs Neutral baseline`,
                isAdverse: (portfolioData?.overall_claim_surge_pct || 0) > 0,
              }}
            />
          </div>

          {/* 3. Analytics 7:5 Split: Kaplan-Meier Curve (Left 7) & Hazard Table (Right 5) */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* LEFT (7 Cols): Kaplan-Meier Survival Curves by ENSO Phase */}
            <div className="lg:col-span-7 bg-white p-5 border border-[var(--border-ledger)]">
              <SectionHeading
                title="Kaplan-Meier Survival Curves by ENSO Phase"
                subtitle="Probability of avoiding a crop-failure claim trigger S(t) across days since sowing."
                metaSlot={
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setShowKMDataTable(!showKMDataTable)}
                      className="text-[12px] underline text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]"
                    >
                      {showKMDataTable ? 'Hide Data Table' : 'Show Data Table'}
                    </button>
                    <DataTag isSimulated />
                  </div>
                }
              />

              {/* Accessible Recharts Line Chart with direct line-end labels in right margin */}
              <div
                role="img"
                aria-label="Kaplan-Meier survival curves comparing El Niño, Neutral, and La Niña cohorts with 95% confidence intervals"
                className="w-full h-80 pt-2"
              >
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={kmCurveData} margin={{ top: 15, right: 110, left: -10, bottom: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="var(--border-ledger)" />
                    <XAxis
                      dataKey="day"
                      stroke="var(--ink-secondary)"
                      fontSize={12}
                      tickLine={false}
                      label={{ value: 'Days Since Sowing (t)', position: 'insideBottom', offset: -12, fill: 'var(--ink-secondary)', fontSize: 12 }}
                    />
                    <YAxis
                      domain={[0.7, 1.0]}
                      stroke="var(--ink-secondary)"
                      fontSize={12}
                      tickFormatter={(v) => `${(v * 100).toFixed(0)}%`}
                      label={{ value: 'Survival Probability S(t)', angle: -90, position: 'insideLeft', fill: 'var(--ink-secondary)', fontSize: 12 }}
                    />
                    <RechartsTooltip
                      formatter={(val: any) => [`${(Number(val) * 100).toFixed(1)}%`, '']}
                      labelFormatter={(l) => `Day ${l} after sowing`}
                      contentStyle={{ backgroundColor: 'var(--bg-surface)', borderColor: 'var(--border-strong)', fontSize: '12px' }}
                    />

                    {/* El Niño (Solid Crimson Line with Shaded CI and Line-end Label) */}
                    <Area type="monotone" dataKey="sNinoCiLow" stroke="none" fill="var(--hazard-critical)" fillOpacity={0.08} />
                    <Area type="monotone" dataKey="sNinoCiUp" stroke="none" fill="var(--hazard-critical)" fillOpacity={0.08} />
                    <Line
                      type="monotone"
                      dataKey="sNino"
                      stroke="var(--hazard-critical)"
                      strokeWidth={2.5}
                      dot={false}
                      label={(props: any) => {
                        const { index, x, y } = props;
                        if (index === kmCurveData.length - 1 && x != null && y != null) {
                          return (
                            <text x={Number(x) + 8} y={Number(y) + 4} fill="var(--hazard-critical)" fontSize={11} fontWeight={600}>
                              El Niño (Severe)
                            </text>
                          );
                        }
                        return null;
                      }}
                    />

                    {/* Neutral (Dashed Slate Line with Line-end Label) */}
                    <Line
                      type="monotone"
                      dataKey="sNeutral"
                      stroke="var(--hazard-neutral)"
                      strokeWidth={2}
                      strokeDasharray="5 5"
                      dot={false}
                      label={(props: any) => {
                        const { index, x, y } = props;
                        if (index === kmCurveData.length - 1 && x != null && y != null) {
                          return (
                            <text x={Number(x) + 8} y={Number(y) + 4} fill="var(--hazard-neutral)" fontSize={11} fontWeight={500}>
                              Neutral (Baseline)
                            </text>
                          );
                        }
                        return null;
                      }}
                    />

                    {/* La Niña (Dotted Green Line with Line-end Label) */}
                    <Line
                      type="monotone"
                      dataKey="sNina"
                      stroke="var(--hazard-low)"
                      strokeWidth={2}
                      strokeDasharray="2 2"
                      dot={false}
                      label={(props: any) => {
                        const { index, x, y } = props;
                        if (index === kmCurveData.length - 1 && x != null && y != null) {
                          return (
                            <text x={Number(x) + 8} y={Number(y) + 4} fill="var(--hazard-low)" fontSize={11} fontWeight={500}>
                              La Niña (Favorable)
                            </text>
                          );
                        }
                        return null;
                      }}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>

              {/* Accessible Data Table Fallback */}
              {showKMDataTable && (
                <div className="mt-4 pt-3 border-t border-[var(--border-ledger)] overflow-x-auto">
                  <table className="w-full text-left text-[12px] tabular-nums">
                    <thead>
                      <tr className="border-b border-stone-200 text-[var(--ink-tertiary)] uppercase text-[11px]">
                        <th className="py-1">Day</th>
                        <th className="py-1">El Niño S(t)</th>
                        <th className="py-1">Neutral S(t)</th>
                        <th className="py-1">La Niña S(t)</th>
                      </tr>
                    </thead>
                    <tbody>
                      {kmCurveData.map((r) => (
                        <tr key={r.day} className="border-b border-stone-100 hover:bg-stone-50">
                          <td className="py-1">Day {r.day}</td>
                          <td className="py-1 text-[var(--hazard-critical)]">{formatPercent(r.sNino * 100, 1)}</td>
                          <td className="py-1">{formatPercent(r.sNeutral * 100, 1)}</td>
                          <td className="py-1 text-[var(--hazard-low)]">{formatPercent(r.sNina * 100, 1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* RIGHT (5 Cols): Dense Sortable Hazard Table */}
            <div className="lg:col-span-5 bg-white p-5 border border-[var(--border-ledger)] flex flex-col justify-between">
              <div>
                <SectionHeading
                  title="District Hazard Ranking"
                  subtitle="Relative hazard score and projected claims per notified area."
                  metaSlot={
                    <select
                      value={districtFilter}
                      onChange={(e) => setDistrictFilter(e.target.value)}
                      aria-label="Filter district"
                      className="text-[12px] bg-[var(--bg-subtle)] border border-[var(--border-ledger)] px-2 py-1 rounded-xs"
                    >
                      <option value="All">All Districts (12)</option>
                      {portfolioData?.district_rankings.map((d) => (
                        <option key={d.district} value={d.district}>
                          {d.district}
                        </option>
                      ))}
                    </select>
                  }
                />

                {filteredRankings.length === 0 ? (
                  <EmptyState onAction={() => setDistrictFilter('All')} />
                ) : (
                  <div className="overflow-x-auto max-h-[380px] overflow-y-auto border border-[var(--border-ledger)] relative">
                    <table className="w-full text-left border-collapse text-[13px] tabular-nums">
                      <thead className="sticky top-0 bg-[var(--bg-subtle)] z-20 shadow-[0_1px_0_0_var(--border-strong)]">
                        <tr className="text-[11px] font-semibold tracking-wider uppercase text-[var(--ink-tertiary)] bg-[var(--bg-subtle)]">
                          <th className="py-2 px-2 bg-[var(--bg-subtle)]">
                            <button
                              type="button"
                              onClick={() => handleSort('rank')}
                              aria-sort={sortField === 'rank' ? (sortOrder === 'asc' ? 'ascending' : 'descending') : 'none'}
                              className="font-semibold text-left uppercase text-[var(--ink-tertiary)] hover:text-black"
                            >
                              #
                            </button>
                          </th>
                          <th className="py-2 px-2 bg-[var(--bg-subtle)]">
                            <button
                              type="button"
                              onClick={() => handleSort('district')}
                              aria-sort={sortField === 'district' ? (sortOrder === 'asc' ? 'ascending' : 'descending') : 'none'}
                              className="font-semibold text-left uppercase text-[var(--ink-tertiary)] hover:text-black"
                            >
                              District
                            </button>
                          </th>
                          <th className="py-2 px-2 text-right bg-[var(--bg-subtle)]">
                            <button
                              type="button"
                              onClick={() => handleSort('hazard_multiplier')}
                              aria-sort={sortField === 'hazard_multiplier' ? (sortOrder === 'asc' ? 'ascending' : 'descending') : 'none'}
                              className="font-semibold text-right w-full uppercase text-[var(--ink-tertiary)] hover:text-black"
                              title="Hazard Multiplier: Ratio of model cumulative claim probability under current ENSO to Neutral baseline for the same district."
                            >
                              Hazard Multiplier*
                            </button>
                          </th>
                          <th className="py-2 px-2 text-right bg-[var(--bg-subtle)]">
                            <button
                              type="button"
                              onClick={() => handleSort('current_enso_expected_claims')}
                              aria-sort={sortField === 'current_enso_expected_claims' ? (sortOrder === 'asc' ? 'ascending' : 'descending') : 'none'}
                              className="font-semibold text-right w-full uppercase text-[var(--ink-tertiary)] hover:text-black"
                            >
                              Claims (Units)
                            </button>
                          </th>
                        </tr>
                      </thead>
                      <tbody>
                        {filteredRankings.map((r, idx) => {
                          const isHigh = r.hazard_multiplier >= 1.20;
                          return (
                            <tr
                              key={r.district}
                              className={`border-b border-[var(--border-ledger)] hover:bg-stone-50 ${
                                idx === 0 ? 'border-t-0' : ''
                              } ${
                                idx % 2 === 1 ? 'bg-[var(--bg-subtle)]/40' : 'bg-white'
                              }`}
                            >
                              <td className="py-2 px-2 font-mono text-[12px] text-[var(--ink-secondary)]">{r.rank}</td>
                              <td className="py-2 px-2 font-medium text-[var(--ink-primary)]">
                                {r.district}
                              </td>
                              <td className="py-2 px-2 text-right">
                                <span
                                  className={`inline-block font-semibold px-1 py-0.5 rounded-xs text-[12px] ${
                                    isHigh
                                      ? 'text-[var(--hazard-critical)] bg-red-50'
                                      : 'text-[var(--ink-secondary)]'
                                  }`}
                                >
                                  {formatRatio(r.hazard_multiplier)}
                                </span>
                              </td>
                              <td className="py-2 px-2 text-right font-medium">
                                {r.current_enso_expected_claims.toFixed(1)}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Table Footnote */}
              <p className="text-[11px] text-[var(--ink-tertiary)] mt-3 pt-2 border-t border-[var(--border-ledger)]">
                *<strong>Hazard Multiplier Definition:</strong> Ratio of model cumulative claim probability under prevailing ENSO condition to Neutral baseline (h_current / h_neutral). Units: Claim triggers in notified areas.
              </p>
            </div>
          </div>

          {/* 4. Reserve Requirement & 30-Day Window Schedule (Full-Width) */}
          <div className="bg-white p-5 border border-[var(--border-ledger)]">
            <SectionHeading
              title="Liquidity Reserve Requirement &amp; Claim Timing Schedule"
              subtitle="Comparison of Cox survival reserving requirement (with 80% uncertainty band) against the static historical loss ratio baseline."
              metaSlot={<DataTag isSimulated />}
            />

            <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
              {/* Range Bar against Naive Baseline */}
              <div className="md:col-span-5 space-y-4 pr-0 md:pr-4 border-b md:border-b-0 md:border-r border-[var(--border-ledger)] pb-4 md:pb-0">
                <div className="flex justify-between items-baseline">
                  <div>
                    <span className="text-[12px] font-medium uppercase tracking-wider text-[var(--ink-tertiary)]">
                      Required Model Reserve
                    </span>
                    <div className="text-[26px] font-bold text-[var(--ink-primary)] tabular-nums mt-0.5">
                      {formatCrore(whatIfData?.reserve_requirement.point_estimate_crore || 10.85)}
                    </div>
                  </div>
                  <div className="text-right">
                    <span className="text-[11px] uppercase font-mono text-[var(--ink-tertiary)]">80% Range Band</span>
                    <div className="text-[13px] font-medium text-[var(--ink-secondary)] tabular-nums">
                      {formatCrore(whatIfData?.reserve_requirement.ci_80_lower_crore || 9.15)} – {formatCrore(whatIfData?.reserve_requirement.ci_80_upper_crore || 11.73)}
                    </div>
                  </div>
                </div>

                {/* Visual Range Bar Comparison */}
                <div className="relative pt-4 pb-2">
                  <div className="h-3 w-full bg-stone-200 rounded-xs relative">
                    {/* 80% Confidence Band (Shaded Bar) */}
                    <div
                      className="absolute top-0 bottom-0 bg-amber-200 border-l border-r border-amber-600 rounded-xs"
                      style={{ left: '35%', width: '38%' }}
                      title="80% Uncertainty Band"
                    />
                    {/* Point Estimate Marker */}
                    <div
                      className="absolute top--1 w-2.5 h-5 bg-[var(--accent-ochre)] -ml-1 rounded-xs"
                      style={{ left: '54%' }}
                      title="Point Estimate"
                    />
                    {/* Naive Baseline Marker */}
                    <div
                      className="absolute top--2 bottom--2 w-0.5 bg-[var(--hazard-critical)]"
                      style={{ left: '26%' }}
                      title="Naive Historical 7.5% Baseline"
                    />
                  </div>
                  <div className="flex justify-between text-[11px] text-[var(--ink-tertiary)] mt-2 select-none">
                    <span className="text-[var(--hazard-critical)] font-semibold">
                      Naive 7.5% Baseline: {formatCrore(whatIfData?.naive_baseline_comparison.naive_baseline_reserve_crore || 8.21)}
                    </span>
                    <span className="font-semibold text-[var(--accent-ochre)]">
                      Model Reserve: {formatCrore(whatIfData?.reserve_requirement.point_estimate_crore || 10.85)}
                    </span>
                  </div>
                </div>

                {(() => {
                  const reserveGap = whatIfData?.naive_baseline_comparison.reserve_gap_crore ?? 0;
                  const underReservedPct = whatIfData?.naive_baseline_comparison.under_reserved_pct ?? 0;
                  const scenarioName = whatIfData?.scenario_applied || 'Moderate El Niño';

                  if (reserveGap <= 0) {
                    return (
                      <div className="p-3 bg-emerald-50 border border-emerald-200 text-[12px] text-emerald-900">
                        <strong>Reserve Sufficiency:</strong> No material under-reserving in this scenario (Model Reserve is within or below historical naive baseline).
                      </div>
                    );
                  }

                  return (
                    <div className="p-3 bg-red-50/60 border border-red-200 text-[12px] text-[var(--hazard-critical)]">
                      <strong>Reserving Gap:</strong> Historical static average under-reserves by{' '}
                      <span className="font-semibold tabular-nums">
                        {formatCrore(reserveGap)} ({underReservedPct}% shortfall)
                      </span>{' '}
                      under {scenarioName} conditions.
                    </div>
                  );
                })()}
              </div>

              {/* 30-Day Window Schedule Table */}
              <div className="md:col-span-7">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <h3 className="text-[13px] font-semibold text-[var(--ink-primary)] uppercase tracking-wide">
                    Expected Claim Triggers Per 30-Day Window
                  </h3>
                  <span className="text-[11px] font-mono text-amber-800 bg-amber-50 px-2 py-0.5 border border-amber-200 rounded-xs">
                    Scenario: {whatIfData?.scenario_applied || 'Moderate El Niño'} ({whatIfData?.expected_claims?.point_estimate?.toFixed(1) || '19.0'} total claims across {portfolioData?.total_portfolio_units || 1564} units)
                  </span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-[12px] tabular-nums border border-[var(--border-ledger)]">
                    <thead className="bg-[var(--bg-subtle)] border-b border-[var(--border-ledger)]">
                      <tr className="text-[11px] uppercase tracking-wider text-[var(--ink-tertiary)]">
                        <th className="py-2 px-3">Crop Stage Window</th>
                        <th className="py-2 px-3 text-right">Expected Claims</th>
                        <th className="py-2 px-3 text-right">Required Liquidity</th>
                        <th className="py-2 px-3 text-right">Hazard Share</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(whatIfData?.temporal_windows || [
                        { window_days: 'Days 1-30', expected_claims: 3.06, expected_payout_lakh: 132.3 },
                        { window_days: 'Days 31-60', expected_claims: 5.07, expected_payout_lakh: 219.07 },
                        { window_days: 'Days 61-90', expected_claims: 6.01, expected_payout_lakh: 259.59 },
                        { window_days: 'Days 91-120', expected_claims: 5.58, expected_payout_lakh: 240.94 },
                        { window_days: 'Days 121-150', expected_claims: 2.97, expected_payout_lakh: 128.41 },
                      ])
                        // Omit 151+ days if not applicable
                        .filter((w) => w.expected_claims > 0 || w.window_days !== 'Days 151-180')
                        .map((w) => (
                          <tr key={w.window_days} className="border-b border-stone-100 hover:bg-stone-50">
                            <td className="py-1.5 px-3 font-medium text-[var(--ink-primary)]">
                              {w.window_days}
                            </td>
                            <td className="py-1.5 px-3 text-right font-medium">
                              {w.expected_claims.toFixed(2)} units
                            </td>
                            <td className="py-1.5 px-3 text-right font-semibold text-[var(--ink-primary)]">
                              {formatLakh(w.expected_payout_lakh)}
                            </td>
                            <td className="py-1.5 px-3 text-right text-[var(--ink-secondary)]">
                              {formatPercent((w.expected_claims / 24.0) * 100, 1)}
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          </div>

          {/* 5. Small-Multiples: Crop Hazard Trajectories (Shared Y-Axis Scale) */}
          <div className="bg-white p-5 border border-[var(--border-ledger)]">
            <SectionHeading
              title={`Crop Vulnerability Small-Multiples (${selectedSeason} Season)`}
              subtitle={`Comparative failure risk under Neutral vs Moderate El Niño across ${selectedSeason} crops (shared vertical scale 0% to 25%).`}
              metaSlot={<DataTag isSimulated />}
            />

            <div className={`grid grid-cols-1 sm:grid-cols-2 ${selectedSeason === 'Rabi' ? 'lg:grid-cols-3' : 'lg:grid-cols-5'} gap-4 pt-2`}>
              {cropsSmallMultiples.map((crop) => (
                <div
                  key={crop.name}
                  className="p-3 border border-[var(--border-ledger)] bg-[var(--bg-subtle)]/30 flex flex-col justify-between"
                >
                  <div>
                    <div className="flex justify-between items-baseline mb-1">
                      <span className="font-serif font-bold text-[14px] text-[var(--ink-primary)]">
                        {crop.name}
                      </span>
                      <span className="text-[11px] font-mono text-[var(--ink-tertiary)]">
                        {crop.seasonDays} days
                      </span>
                    </div>

                    {/* Shared Scale Risk Bar (0 to 25%) */}
                    <div className="space-y-1.5 my-3">
                      <div>
                        <div className="flex justify-between text-[11px] text-[var(--ink-secondary)] mb-0.5">
                          <span>Neutral</span>
                          <span className="font-medium tabular-nums">{crop.baseRisk}</span>
                        </div>
                        <div className="h-1.5 w-full bg-stone-200 rounded-xs overflow-hidden">
                          <div
                            className="h-full bg-slate-500 rounded-xs"
                            style={{ width: `${(parseFloat(crop.baseRisk) / 25.0) * 100}%` }}
                          />
                        </div>
                      </div>

                      <div>
                        <div className="flex justify-between text-[11px] text-[var(--hazard-critical)] mb-0.5">
                          <span className="font-medium">El Niño</span>
                          <span className="font-bold tabular-nums">{crop.ninoRisk}</span>
                        </div>
                        <div className="h-1.5 w-full bg-stone-200 rounded-xs overflow-hidden">
                          <div
                            className="h-full bg-[var(--hazard-critical)] rounded-xs"
                            style={{ width: `${(parseFloat(crop.ninoRisk) / 25.0) * 100}%` }}
                          />
                        </div>
                      </div>
                    </div>
                  </div>

                  <p className="text-[11px] text-[var(--ink-tertiary)] pt-2 border-t border-stone-200">
                    Harvest cutoff: Day {crop.seasonDays}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
};
