import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { NavLink } from 'react-router-dom';
import { AppShell } from '../components/AppShell';
import { SectionHeading } from '../components/SectionHeading';
import { StatFigure } from '../components/StatFigure';
import { SkeletonLoader } from '../components/SkeletonLoader';
import { ErrorState } from '../components/ErrorState';
import { DataTag } from '../components/DataTag';
import { useMeta } from '../context/MetaContext';
import { postWhatIf } from '../lib/api';
import { formatCrore } from '../lib/formatters';

export const ScenarioLab: React.FC = () => {
  const meta = useMeta();
  // Query param state override (?state=loading|empty|error)
  const queryParams = new URLSearchParams(window.location.search);
  const paramState = queryParams.get('state') as 'loading' | 'empty' | 'error' | null;

  const [simulatedState, setSimulatedState] = useState<'default' | 'loading' | 'empty' | 'error'>(
    paramState || 'default'
  );

  // Scenario Lab State
  const [labDistrict, setLabDistrict] = useState(meta.districts[0]);
  const [labCrop, setLabCrop] = useState(meta.crops[0]);
  const [labScenario, setLabScenario] = useState<'neutral' | 'moderate' | 'strong'>('moderate');
  const [labPortfolioSize, setLabPortfolioSize] = useState(
    Number(meta.validation.what_if_portfolio_size.default ?? meta.validation.what_if_portfolio_size.min)
  );

  const perUnitSumInsuredInr =
    Number(meta.validation.sum_insured_per_acre_inr.default ?? meta.validation.sum_insured_per_acre_inr.min) *
    Number(meta.validation.area_acres.default ?? meta.validation.area_acres.min);

  // Load What-If Reserve Scenarios
  const {
    data: whatIfData,
    isLoading: isWhatIfLoading,
    isError: isWhatIfError,
    refetch: refetchWhatIf,
  } = useQuery({
    queryKey: ['whatIfReserve', labDistrict, labCrop, labScenario, labPortfolioSize],
    queryFn: () =>
      postWhatIf({
        district: labDistrict,
        crop: labCrop,
        scenario: labScenario,
        portfolio_size: labPortfolioSize,
        sum_insured_inr: labPortfolioSize * perUnitSumInsuredInr,
      }),
    staleTime: 60000,
  });

  const isLoading = simulatedState === 'loading' || (simulatedState === 'default' && isWhatIfLoading);
  const isError = simulatedState === 'error' || (simulatedState === 'default' && isWhatIfError);

  return (
    <AppShell
      modelVersion={whatIfData?.model_version}
      simulatedState={simulatedState}
      onStateChange={setSimulatedState}
    >
      {/* 1. Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-4">
        <div>
          <h1 className="text-[22px] font-bold font-serif text-[var(--ink-primary)] tracking-tight">
            Data Analysis &amp; Scenario Lab
          </h1>
          <p className="text-[13px] text-[var(--ink-secondary)] mt-0.5">
            Area-yield risk assessment under Pacific SST anomalies for {meta.districts.length} notified districts in {meta.pilot_state}.
          </p>
        </div>
      </div>

      {/* 2. Sub-Tab Navigation Strip (Between Overview and Scenario Lab) */}
      <div className="flex border-b border-[var(--border-ledger)] bg-[var(--bg-surface)] px-2 mb-6 text-[13px]">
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

      {/* 3. Main Content Renderers */}
      {isLoading ? (
        <SkeletonLoader />
      ) : isError ? (
        <ErrorState
          onRetry={() => {
            setSimulatedState('default');
            refetchWhatIf();
          }}
        />
      ) : (
        <div className="space-y-6">
          <div className="bg-[var(--bg-surface)] p-5 border border-[var(--border-ledger)]">
            <h3 className="font-serif font-semibold text-[16px] mb-2 text-[var(--ink-primary)]">
              Climate Scenario Stress-Testing Lab
            </h3>
            <p className="text-[13px] text-[var(--ink-secondary)] mb-4">
              Simulate reserve requirements, claim trigger timing, and survival curves under macro-climatic Pacific warming shocks.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-4 gap-4 p-4 bg-[var(--bg-subtle)] border border-[var(--border-ledger)] text-[13px]">
              <div>
                <label htmlFor="lab-district" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                  District
                </label>
                <select
                  id="lab-district"
                  value={labDistrict}
                  onChange={(e) => setLabDistrict(e.target.value)}
                  className="w-full bg-[var(--bg-surface)] border border-[var(--border-ledger)] px-2.5 py-1.5 text-[13px]"
                >
                  {meta.districts.map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="lab-crop" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                  Crop
                </label>
                <select
                  id="lab-crop"
                  value={labCrop}
                  onChange={(e) => setLabCrop(e.target.value)}
                  className="w-full bg-[var(--bg-surface)] border border-[var(--border-ledger)] px-2.5 py-1.5 text-[13px]"
                >
                  {meta.crops.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="lab-scenario" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                  Climate Scenario
                </label>
                <select
                  id="lab-scenario"
                  value={labScenario}
                  onChange={(e) => setLabScenario(e.target.value as any)}
                  className="w-full bg-[var(--bg-surface)] border border-[var(--border-ledger)] px-2.5 py-1.5 text-[13px]"
                >
                  {meta.scenarios.map((sc) => (
                    <option key={sc.key} value={sc.key}>{sc.label}</option>
                  ))}
                </select>
              </div>

              <div>
                <label htmlFor="lab-units" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
                  Portfolio Units
                </label>
                <input
                  id="lab-units"
                  type="number"
                  min={meta.validation.what_if_portfolio_size.min}
                  max={meta.validation.what_if_portfolio_size.max}
                  value={Number.isNaN(labPortfolioSize) ? '' : labPortfolioSize}
                  onChange={(e) => {
                    const val = e.target.value;
                    setLabPortfolioSize(val === '' ? (NaN as any) : Number(val));
                  }}
                  className="w-full bg-[var(--bg-surface)] border border-[var(--border-ledger)] px-2.5 py-1.5 text-[13px] font-mono"
                />
              </div>
            </div>
          </div>

          {/* Reserve & Payout Schedule Component re-used with Scenario Parameters */}
          <div className="bg-[var(--bg-surface)] p-5 border border-[var(--border-ledger)]">
            <SectionHeading
              title={`Stress-Test Reserve Requirement (${whatIfData?.scenario_applied ?? 'Unavailable'})`}
              subtitle={`Comparison of ${meta.model_family} reserving requirement (with ${meta.assumptions.parameter_uncertainty_band_pct}% uncertainty band) against the static historical loss ratio baseline.`}
              metaSlot={<DataTag isSimulated />}
            />

            {!whatIfData ? (
              <ErrorState message="Scenario reserve computation unavailable." onRetry={() => refetchWhatIf()} />
            ) : (
              <>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 my-4">
                  <StatFigure
                    label="Point Estimate Reserve"
                    value={formatCrore(whatIfData.reserve_requirement.point_estimate_crore)}
                    subValue={meta.model_family}
                    isSimulated
                  />
                  <StatFigure
                    label={`${meta.assumptions.parameter_uncertainty_band_pct}% Reserving Band`}
                    value={`${formatCrore(whatIfData.reserve_requirement.ci_80_lower_crore)} – ${formatCrore(whatIfData.reserve_requirement.ci_80_upper_crore)}`}
                    subValue="Bootstrap CI"
                    isSimulated
                  />
                  <StatFigure
                    label="Naive Baseline Gap"
                    value={formatCrore(whatIfData.naive_baseline_comparison.reserve_gap_crore)}
                    subValue={`Under-reserved by ${whatIfData.naive_baseline_comparison.under_reserved_pct}%`}
                    isSimulated
                  />
                </div>

                <div className="overflow-x-auto mt-4">
                  <table className="w-full text-[13px] border border-[var(--border-ledger)]">
                    <thead className="bg-[var(--bg-subtle)] text-[11px] text-[var(--ink-tertiary)] uppercase font-medium">
                      <tr>
                        <th className="py-2 px-3 text-left">Season Window</th>
                        <th className="py-2 px-3 text-right">Expected Triggered Claims</th>
                        <th className="py-2 px-3 text-right">Liquidity Required (₹ Lakh)</th>
                        <th className="py-2 px-3 text-right">Liquidity Required (₹ Crore)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-ledger)] font-mono text-[12px]">
                      {whatIfData.temporal_windows?.map((w) => (
                        <tr key={w.window_days} className="hover:bg-stone-50">
                          <td className="py-2 px-3 text-left font-sans">{w.window_days}</td>
                          <td className="py-2 px-3 text-right">{w.expected_claims.toFixed(2)}</td>
                          <td className="py-2 px-3 text-right">{w.expected_payout_lakh.toFixed(2)}</td>
                          <td className="py-2 px-3 text-right font-bold text-[var(--accent-ochre-dark)]">
                            {w.expected_payout_crore.toFixed(3)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="text-[11px] text-[var(--ink-tertiary)] mt-2">
                  * Modeled on claim trigger timing, not settlement schedule. {meta.assumptions.loss_severity_pct}% empirical loss severity applied.
                </p>
              </>
            )}
          </div>
        </div>
      )}
    </AppShell>
  );
};
