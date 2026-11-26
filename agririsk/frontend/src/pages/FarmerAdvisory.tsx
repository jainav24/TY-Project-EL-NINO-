import React, { useState, useEffect } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useParams, useSearchParams } from 'react-router-dom';
import { AppShell } from '../components/AppShell';
import { SectionHeading } from '../components/SectionHeading';
import { StatFigure } from '../components/StatFigure';
import { DataTag } from '../components/DataTag';
import { fetchAdvisory } from '../lib/api';
import type { FarmerAdvisoryResponse } from '../lib/api';
import { formatPercent } from '../lib/formatters';

const DISTRICTS = [
  'Akola', 'Amravati', 'Buldhana', 'Washim', 'Yavatmal', 'Wardha',
  'Nagpur', 'Chandrapur', 'Nanded', 'Parbhani', 'Beed', 'Jalna'
];

const CROPS = ['Soybean', 'Cotton', 'Pigeon Pea', 'Jowar', 'Rice', 'Gram', 'Wheat'];

export const FarmerAdvisory: React.FC = () => {
  const { district: routeDistrict, crop: routeCrop } = useParams<{ district?: string; crop?: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const initialDistrict = routeDistrict || searchParams.get('district') || 'Akola';
  const initialCrop = routeCrop || searchParams.get('crop') || 'Soybean';

  const [selectedDistrict, setSelectedDistrict] = useState(initialDistrict);
  const [selectedCrop, setSelectedCrop] = useState(initialCrop);

  // Sync state if route params change
  useEffect(() => {
    if (routeDistrict && routeDistrict !== selectedDistrict) {
      setSelectedDistrict(routeDistrict);
    }
    if (routeCrop && routeCrop !== selectedCrop) {
      setSelectedCrop(routeCrop);
    }
  }, [routeDistrict, routeCrop]);

  const { data: advisory, isLoading, isError, refetch } = useQuery<FarmerAdvisoryResponse>({
    queryKey: ['advisory', selectedDistrict, selectedCrop],
    queryFn: () => fetchAdvisory(selectedDistrict, selectedCrop),
  });

  const handleDistrictChange = (d: string) => {
    setSelectedDistrict(d);
    setSearchParams({ district: d, crop: selectedCrop });
  };

  const handleCropChange = (c: string) => {
    setSelectedCrop(c);
    setSearchParams({ district: selectedDistrict, crop: c });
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
        {/* Banner: Public Access & Notice */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <SectionHeading
            title="Public Farmer Early-Warning Advisory"
            subtitle="Free, no-login climate and agronomic advisory for farmers in rain-fed Maharashtra."
            metaSlot={<DataTag isSimulated />}
          />

          <span className="text-[11px] font-mono uppercase px-2.5 py-1 bg-stone-100 text-stone-700 border border-stone-300 rounded-xs">
            Open Access (No Login Required)
          </span>
        </div>

        {/* Selection Strip */}
        <div className="bg-white p-4 border border-[var(--border-ledger)] flex flex-wrap items-center gap-4 text-[13px]">
          <div>
            <label htmlFor="adv-district" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
              Select Your District
            </label>
            <select
              id="adv-district"
              value={selectedDistrict}
              onChange={(e) => handleDistrictChange(e.target.value)}
              className="bg-[var(--bg-subtle)] border border-[var(--border-ledger)] px-3 py-1.5 text-[13px]"
            >
              {DISTRICTS.map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="adv-crop" className="block text-[11px] font-medium uppercase text-[var(--ink-tertiary)] mb-1">
              Select Your Sown Crop
            </label>
            <select
              id="adv-crop"
              value={selectedCrop}
              onChange={(e) => handleCropChange(e.target.value)}
              className="bg-[var(--bg-subtle)] border border-[var(--border-ledger)] px-3 py-1.5 text-[13px]"
            >
              {CROPS.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>

          <button
            onClick={() => refetch()}
            className="ml-auto text-[12px] bg-white border border-[var(--border-ledger)] px-3 py-1.5 hover:bg-[var(--bg-subtle)] text-[var(--ink-secondary)] self-end"
          >
            Update Advisory
          </button>
        </div>

        {/* Loading / Error States */}
        {isLoading && (
          <div className="bg-white p-10 border border-[var(--border-ledger)] text-center text-[13px] animate-pulse">
            Fetching latest regional ENSO indicators and agronomic recommendations...
          </div>
        )}

        {isError && (
          <div className="bg-white p-10 border border-[var(--border-ledger)] text-center text-[var(--hazard-high)] text-[13px]">
            Could not retrieve advisory. Please verify network or backend status.
          </div>
        )}

        {/* Advisory Card */}
        {advisory && !isLoading && (
          <div className="space-y-6">
            {/* Top Alert Bar */}
            <div
              className={`p-4 border-l-4 ${
                advisory.climate_hazard_level === 'Severe'
                  ? 'bg-red-50 border-red-600 text-red-950'
                  : advisory.climate_hazard_level === 'Elevated'
                  ? 'bg-amber-50 border-[var(--accent-ochre)] text-[var(--accent-ochre-dark)]'
                  : 'bg-emerald-50 border-emerald-600 text-emerald-950'
              }`}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-serif font-bold text-[16px]">
                  Climate Hazard Status: {advisory.climate_hazard_level} Risk
                </span>
                <span className="text-[12px] font-mono">
                  {advisory.current_enso_phase} (ONI: {advisory.current_oni_anomaly > 0 ? `+${advisory.current_oni_anomaly}` : advisory.current_oni_anomaly} &deg;C)
                </span>
              </div>
              <p className="text-[13px] mt-1">
                Regional climate signals indicate {advisory.climate_hazard_level.toLowerCase()} probability of dry spells affecting {advisory.district} during the {advisory.season} cycle.
              </p>
            </div>

            {/* Metrics Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <StatFigure
                label="Crop Failure Risk"
                value={formatPercent(advisory.estimated_crop_failure_risk_pct)}
                subValue="Area-yield risk"
                isSimulated
              />
              <StatFigure
                label="ENSO Anomaly"
                value={`${advisory.current_oni_anomaly > 0 ? `+${advisory.current_oni_anomaly}` : advisory.current_oni_anomaly} °C`}
                subValue={advisory.current_enso_phase}
              />
              <StatFigure
                label="Vulnerability Window"
                value="Days 60–120"
                subValue="Flowering stage"
              />
            </div>

            {/* Practical Agronomic Guidance */}
            <div className="bg-white p-5 border border-[var(--border-ledger)]">
              <h3 className="font-serif font-semibold text-[15px] mb-3 pb-2 border-b border-[var(--border-ledger)]">
                Agronomic Resilience Measures for {advisory.crop} in {advisory.district}
              </h3>

              <ul className="space-y-2.5 text-[13px] text-[var(--ink-secondary)]">
                {advisory.agronomic_recommendations.map((rec, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="text-[var(--accent-ochre)] font-bold">&bull;</span>
                    <span>{rec}</span>
                  </li>
                ))}
              </ul>
            </div>

            {/* Non-Negotiable Disclaimers */}
            <div className="p-4 bg-stone-100 border border-[var(--border-ledger)] text-[12px] text-[var(--ink-secondary)] space-y-1">
              <p>
                <strong>Area-Level Notice:</strong> These risk estimates reflect regional probability modeled at the notified unit ({advisory.district} &times; {advisory.crop}) level under PMFBY area-yield parameters. Individual farm yields will vary based on local topography and micro-irrigation access.
              </p>
              <p className="text-[11px] text-[var(--ink-tertiary)] pt-1">
                * All claim records are simulated from calibrated historical DGP. Real-time NOAA CPC ONI observations applied.
              </p>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
};