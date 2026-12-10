import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AppShell } from '../components/AppShell';
import { SectionHeading } from '../components/SectionHeading';
import { DataTag } from '../components/DataTag';
import { ErrorState } from '../components/ErrorState';
import { useMeta } from '../context/MetaContext';
import { fetchModelCard } from '../lib/api';
import type { ModelCardResponse } from '../lib/api';

export const ModelCardPage: React.FC = () => {
  const meta = useMeta();
  const [activeTab, setActiveTab] = useState<'specs' | 'hazard_ratios' | 'validation' | 'rating'>('specs');

  const { data: card, isLoading, isError, refetch } = useQuery<ModelCardResponse>({
    queryKey: ['model_card'],
    queryFn: fetchModelCard,
  });

  return (
    <AppShell modelVersion={card?.model_version}>
      <div className="space-y-6">
        <SectionHeading
          title="Actuarial Model Card &amp; Audit Specifications"
          subtitle="Model specifications, Cox Proportional Hazards validation metrics, and rating assumptions."
          metaSlot={<DataTag isSimulated />}
        />

        {/* Tab Strip */}
        <div className="flex border-b border-[var(--border-ledger)] bg-white px-2 text-[13px]">
          <button
            onClick={() => setActiveTab('specs')}
            className={`py-2 px-4 border-b-2 font-medium ${
              activeTab === 'specs'
                ? 'border-[var(--accent-ochre)] text-[var(--accent-ochre)] font-semibold'
                : 'border-transparent text-[var(--ink-secondary)]'
            }`}
          >
            Model Architecture
          </button>
          <button
            onClick={() => setActiveTab('hazard_ratios')}
            className={`py-2 px-4 border-b-2 font-medium ${
              activeTab === 'hazard_ratios'
                ? 'border-[var(--accent-ochre)] text-[var(--accent-ochre)] font-semibold'
                : 'border-transparent text-[var(--ink-secondary)]'
            }`}
          >
            Hazard Ratios &amp; Inception Audit
          </button>
          <button
            onClick={() => setActiveTab('validation')}
            className={`py-2 px-4 border-b-2 font-medium ${
              activeTab === 'validation'
                ? 'border-[var(--accent-ochre)] text-[var(--accent-ochre)] font-semibold'
                : 'border-transparent text-[var(--ink-secondary)]'
            }`}
          >
            Validation &amp; Calibration
          </button>
          <button
            onClick={() => setActiveTab('rating')}
            className={`py-2 px-4 border-b-2 font-medium ${
              activeTab === 'rating'
                ? 'border-[var(--accent-ochre)] text-[var(--accent-ochre)] font-semibold'
                : 'border-transparent text-[var(--ink-secondary)]'
            }`}
          >
            Rating &amp; Reserving Rules
          </button>
        </div>

        {isLoading && (
          <div className="bg-white p-8 border border-[var(--border-ledger)] text-center text-[13px] animate-pulse">
            Loading actuarial model card...
          </div>
        )}

        {isError && (
          <ErrorState message="Failed to load model card from backend." onRetry={() => refetch()} />
        )}

        {card && !isLoading && (
          <div className="bg-white p-6 border border-[var(--border-ledger)] space-y-6">
            {activeTab === 'specs' && (
              <div className="space-y-4 text-[13px]">
                <h3 className="font-serif font-semibold text-[15px]">Mathematical Specification</h3>
                <div className="p-3 bg-[var(--bg-subtle)] font-mono text-[12px] border border-[var(--border-ledger)]">
                  {card.specification}
                </div>
                <p>
                  <strong>Model Type:</strong> {card.model_type}
                </p>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2">
                  <div className="p-3 bg-stone-50 border border-[var(--border-ledger)]">
                    <span className="text-[11px] uppercase text-[var(--ink-tertiary)] block">Total Units</span>
                    <span className="font-mono font-bold text-[15px]">{card.training_data_summary.total_records}</span>
                  </div>
                  <div className="p-3 bg-stone-50 border border-[var(--border-ledger)]">
                    <span className="text-[11px] uppercase text-[var(--ink-tertiary)] block">Total Events</span>
                    <span className="font-mono font-bold text-[15px]">{card.training_data_summary.total_events}</span>
                  </div>
                  <div className="p-3 bg-stone-50 border border-[var(--border-ledger)]">
                    <span className="text-[11px] uppercase text-[var(--ink-tertiary)] block">Event Rate</span>
                    <span className="font-mono font-bold text-[15px]">{card.training_data_summary.overall_event_rate}%</span>
                  </div>
                  <div className="p-3 bg-stone-50 border border-[var(--border-ledger)]">
                    <span className="text-[11px] uppercase text-[var(--ink-tertiary)] block">Censoring Rate</span>
                    <span className="font-mono font-bold text-[15px]">{card.training_data_summary.overall_censoring_rate}%</span>
                  </div>
                </div>

                <div className="pt-4 border-t border-[var(--border-ledger)]">
                  <h4 className="font-semibold text-[13px] mb-2">Known Limitations &amp; Ethical Constraints</h4>
                  <ul className="list-disc pl-5 space-y-1 text-[12px] text-[var(--ink-secondary)]">
                    {card.known_limitations.map((lim, i) => (
                      <li key={i}>{lim}</li>
                    ))}
                  </ul>
                </div>
              </div>
            )}

            {activeTab === 'hazard_ratios' && (
              <div className="space-y-4">
                <h3 className="font-serif font-semibold text-[15px]">Fitted Covariates &amp; Hazard Multipliers</h3>
                <div className="overflow-x-auto">
                  <table className="w-full text-[13px] border border-[var(--border-ledger)]">
                    <thead className="bg-[var(--bg-subtle)] text-[11px] text-[var(--ink-tertiary)] uppercase font-medium">
                      <tr>
                        <th className="py-2 px-3 text-left">Covariate</th>
                        <th className="py-2 px-3 text-right">Beta Coef</th>
                        <th className="py-2 px-3 text-right">Std Error</th>
                        <th className="py-2 px-3 text-right">Hazard Ratio exp(&beta;)</th>
                        <th className="py-2 px-3 text-right">95% CI</th>
                        <th className="py-2 px-3 text-right">p-value</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--border-ledger)] font-mono text-[12px]">
                      {card.hazard_ratios.map((hr, i) => (
                        <tr key={i} className="hover:bg-stone-50">
                          <td className="py-2 px-3 text-left font-sans font-medium">{hr.covariate}</td>
                          <td className="py-2 px-3 text-right">{hr.coef.toFixed(4)}</td>
                          <td className="py-2 px-3 text-right">{hr.std_error.toFixed(4)}</td>
                          <td className="py-2 px-3 text-right font-bold text-amber-900">{hr.hazard_ratio.toFixed(4)}</td>
                          <td className="py-2 px-3 text-right">[{hr.ci_95_lower.toFixed(2)}, {hr.ci_95_upper.toFixed(2)}]</td>
                          <td className="py-2 px-3 text-right">{hr.p_value < 0.001 ? '< 0.001' : hr.p_value.toFixed(4)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {activeTab === 'validation' && (
              <div className="space-y-4 text-[13px]">
                <h3 className="font-serif font-semibold text-[15px]">Concordance Index Across Out-of-Sample Splits</h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="p-4 bg-[var(--bg-subtle)] border border-[var(--border-ledger)]">
                    <h4 className="font-semibold mb-1">Temporal Holdout ({meta.temporal_holdout_test_label})</h4>
                    <p className="text-[12px] text-[var(--ink-secondary)] mb-2">
                      Train: {meta.temporal_holdout_train_label}. Test: {meta.temporal_holdout_test_label}.
                    </p>
                    <span className="font-mono text-[18px] font-bold text-emerald-900">
                      C-Index: {card.validation_metrics?.temporal_split?.test_concordance_index ?? 'N/A'}
                    </span>
                  </div>

                  <div className="p-4 bg-[var(--bg-subtle)] border border-[var(--border-ledger)]">
                    <h4 className="font-semibold mb-1">Spatial Holdout ({meta.spatial_holdout_test_districts} Districts)</h4>
                    <p className="text-[12px] text-[var(--ink-secondary)] mb-2">
                      Train on {meta.spatial_holdout_train_districts} districts, hold out {meta.spatial_holdout_test_districts} rain-fed districts completely.
                    </p>
                    <span className="font-mono text-[18px] font-bold text-emerald-900">
                      C-Index: {card.validation_metrics?.spatial_split?.test_concordance_index ?? 'N/A'}
                    </span>
                  </div>
                </div>
              </div>
            )}

            {activeTab === 'rating' && (
              <div className="space-y-4 text-[13px]">
                <h3 className="font-serif font-semibold text-[15px]">Actuarial Rating &amp; Reserving Rules</h3>
                <div className="space-y-2">
                  <p>
                    <strong>Area-Level Unit:</strong> PMFBY area-yield basis (district &times; crop notified unit). Individual farmer yields are not rated.
                  </p>
                  <p>
                    <strong>Funding Architecture:</strong> Default model split: {meta.assumptions.funding_gov_default_pct}% Government / {meta.assumptions.funding_private_default_pct}% Private Sponsor / {100 - meta.assumptions.funding_gov_default_pct - meta.assumptions.funding_private_default_pct}% Farmer (configured in scheme catalog &amp; official rules).
                  </p>
                  <p>
                    <strong>Design rule:</strong> Under AgriRisk AI&apos;s design rules, cover is never refused. High risk triggers elevated risk tier with mandatory agronomic advisory. Coverage is never declined.
                  </p>
                  <p>
                    <strong>Climate Index:</strong> {meta.climate_banner.oni_source_label}, labeled as &quot;ONI (legacy index, NOAA CPC)&quot;. In February 2026, NOAA transitioned operational monitoring to RONI (Relative ONI); AgriRisk AI utilizes the calibrated legacy ONI series for consistency with historical models.
                  </p>
                  <p>
                    <strong>Premium Financing:</strong> Instalments are amortized at &le;{card.rating_assumptions?.instalments?.rate_cap_annual_pct ?? meta.assumptions.instalment_rate_cap_pct}% p.a. annual cap — not insurance contract interest.
                  </p>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
};