import React, { useMemo, useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { useMeta } from '../context/MetaContext';
import { classifyEnsoPhase } from '../lib/enso';
import { DataTag } from './DataTag';
import { HelpAssistant } from './HelpAssistant';

const ONI_SEASON_END_MONTH: Record<string, number> = {
  NDJ: 1, DJF: 2, JFM: 3, FMA: 4, MAM: 5, AMJ: 6,
  MJJ: 7, JJA: 8, JAS: 9, ASO: 10, SON: 11, OND: 12,
};

interface AppShellProps {
  children: React.ReactNode;
  ensoPhase?: string;
  oniAnomaly?: number;
  oniPeriod?: string;
  oniStatus?: string;
  season?: string;
  modelVersion?: string;
  simulatedState?: 'default' | 'loading' | 'empty' | 'error';
  onStateChange?: (state: 'default' | 'loading' | 'empty' | 'error') => void;
}

export const AppShell: React.FC<AppShellProps> = ({
  children,
  ensoPhase,
  oniAnomaly,
  oniPeriod,
  oniStatus,
  season,
  modelVersion,
  simulatedState = 'default',
  onStateChange,
}) => {
  const meta = useMeta();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const location = useLocation();

  const activeSeason = useMemo(() => {
    return season || meta.climate_banner.default_season_label;
  }, [season, meta.climate_banner.default_season_label]);

  const effectiveOniStatus = oniStatus || meta.climate_banner.latest_observed_oni_status;
  const activeModelVersion = modelVersion || meta.model_version;

  const currentOniAnomaly =
    oniAnomaly !== undefined && oniAnomaly !== null && !isNaN(oniAnomaly)
      ? oniAnomaly
      : meta.climate_banner.latest_observed_oni;
  const oniSign = currentOniAnomaly >= 0 ? `+${currentOniAnomaly.toFixed(2)}` : `${currentOniAnomaly.toFixed(2)}`;

  const derivedEnsoPhase = useMemo(() => {
    if (ensoPhase) return ensoPhase;
    return (
      classifyEnsoPhase(
        currentOniAnomaly,
        meta.climate_banner.enso_el_nino_threshold,
        meta.climate_banner.enso_la_nina_threshold
      ) || meta.climate_banner.current_enso_phase
    );
  }, [ensoPhase, currentOniAnomaly, meta.climate_banner]);

  const activeOniPeriod = oniPeriod || meta.climate_banner.latest_observed_oni_period;

  // Calculate explicit staleness notice if ONI observation period is older than configured cache threshold
  const stalenessNotice = useMemo(() => {
    if (!activeOniPeriod) return null;
    const match = activeOniPeriod.match(/^([A-Z]{3})\s+(\d{4})/);
    if (!match) return null;
    const obsMonth = ONI_SEASON_END_MONTH[match[1]];
    const obsYear = parseInt(match[2], 10);
    if (!obsMonth || isNaN(obsYear)) return null;
    const now = new Date();
    const monthsAgo = (now.getFullYear() - obsYear) * 12 + (now.getMonth() + 1 - obsMonth);
    if (monthsAgo > meta.sowing_window_limits.max_oni_cache_staleness_months) {
      return `ONI data is ${monthsAgo} months old (latest: ${activeOniPeriod})`;
    }
    return null;
  }, [activeOniPeriod, meta.sowing_window_limits.max_oni_cache_staleness_months]);

  // Determine if the current route is an administrative / insurer view
  const isInsurerAdminView =
    location.pathname.startsWith('/analysis') || location.pathname.startsWith('/policies');

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--ink-primary)] flex flex-col font-sans">
      {/* 0. Accessible Skip Link */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:px-3 focus:py-1.5 focus:bg-[var(--bg-surface)] focus:text-[var(--ink-primary)] focus:border-2 focus:border-[var(--accent-ochre)] focus:font-bold focus:text-[13px] focus:shadow-md focus:outline-none"
      >
        Skip to main content
      </a>

      {/* 1. Top Archival Status Strip */}
      <header className="bg-[var(--bg-surface)] border-b border-[var(--border-strong)] px-4 py-2">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-3 text-[12px]">
          {/* Brand & Archival Masthead */}
          <div className="flex items-center gap-3">
            <span className="font-serif font-bold text-[16px] tracking-tight text-[var(--ink-primary)]">
              AgriRisk AI
            </span>
            <span className="text-[var(--border-strong)] hidden sm:inline">|</span>
            <span className="text-[var(--ink-secondary)] font-medium hidden sm:inline">
              Actuarial Risk &amp; Climate Survival Ledger
            </span>
          </div>

          {/* Dynamic Macro Climate Status Strip */}
          <div className="flex flex-wrap items-center gap-3 sm:gap-4 text-[var(--ink-secondary)]">
            <div className="hidden md:block">
              <span className="text-[var(--ink-tertiary)] uppercase text-[11px] font-medium mr-1">Season:</span>
              <span className="font-medium text-[var(--ink-primary)]">{activeSeason}</span>
            </div>

            <div className="hidden md:inline text-[var(--border-strong)]">•</div>

            <div>
              <span className="text-[var(--ink-tertiary)] uppercase text-[11px] font-medium mr-1">ENSO State:</span>
              <span className="font-medium text-[var(--ink-primary)]">
                {derivedEnsoPhase} (ONI {oniSign} °C, {activeOniPeriod} ({effectiveOniStatus}))
                {stalenessNotice && (
                  <span className="ml-2 px-1.5 py-0.5 text-[10px] font-mono bg-amber-50 text-amber-800 border border-amber-300 rounded-xs">
                    {stalenessNotice}
                  </span>
                )}
              </span>
            </div>

            <div className="hidden sm:inline text-[var(--border-strong)]">•</div>

            <div className="hidden sm:block">
              <span className="text-[var(--ink-tertiary)] uppercase text-[11px] font-medium mr-1">Model:</span>
              <span className="font-mono text-[var(--ink-primary)]">v{activeModelVersion} ({meta.model_family})</span>
            </div>

            {/* Persistent Simulated Data Tag */}
            <DataTag isSimulated />

            {/* Viva Evaluation State Switcher */}
            {onStateChange && (
              <div className="flex items-center gap-1 border-l border-[var(--border-ledger)] pl-3 no-print">
                <label htmlFor="state-select" className="text-[11px] text-[var(--ink-tertiary)]">State:</label>
                <select
                  id="state-select"
                  value={simulatedState}
                  onChange={(e) => onStateChange(e.target.value as any)}
                  className="text-[11px] bg-[var(--bg-subtle)] border border-[var(--border-ledger)] px-1.5 py-0.5 rounded-xs"
                >
                  <option value="default">Default</option>
                  <option value="loading">Loading</option>
                  <option value="empty">Empty</option>
                  <option value="error">Error</option>
                </select>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* 2. Primary Ledger Navigation Bar (4 Modules) */}
      <nav aria-label="Primary navigation" className="bg-[var(--bg-surface)] border-b border-[var(--border-ledger)] px-4">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          {/* Desktop Nav Links (4 Modules) */}
          <div className="hidden sm:flex items-center gap-1 text-[13px]">
            <NavLink
              to="/apply"
              className={({ isActive }) =>
                `px-3 py-2.5 border-b-2 transition-colors flex items-center gap-1.5 ${
                  isActive
                    ? 'border-[var(--ink-primary)] text-[var(--ink-primary)] font-bold'
                    : 'border-transparent text-[var(--ink-secondary)] font-normal hover:text-[var(--ink-primary)] hover:border-[var(--border-strong)]'
                }`
              }
            >
              <span>Apply &amp; Quote</span>
            </NavLink>

            <NavLink
              to="/policies"
              className={({ isActive }) =>
                `px-3 py-2.5 border-b-2 transition-colors flex items-center gap-1.5 ${
                  isActive
                    ? 'border-[var(--ink-primary)] text-[var(--ink-primary)] font-bold'
                    : 'border-transparent text-[var(--ink-secondary)] font-normal hover:text-[var(--ink-primary)] hover:border-[var(--border-strong)]'
                }`
              }
            >
              <span>Policy Register</span>
              <span className="text-[10px] font-mono uppercase px-1 py-0.2 bg-[var(--bg-subtle)] text-[var(--ink-tertiary)] border border-[var(--border-ledger)] rounded-xs">
                Insurer &amp; Govt
              </span>
            </NavLink>

            <NavLink
              to="/analysis"
              className={() => {
                const isActive = location.pathname.startsWith('/analysis');
                return `px-3 py-2.5 border-b-2 transition-colors flex items-center gap-1.5 ${
                  isActive
                    ? 'border-[var(--ink-primary)] text-[var(--ink-primary)] font-bold'
                    : 'border-transparent text-[var(--ink-secondary)] font-normal hover:text-[var(--ink-primary)] hover:border-[var(--border-strong)]'
                }`;
              }}
            >
              <span>Data Analysis</span>
              <span className="text-[10px] font-mono uppercase px-1 py-0.2 bg-[var(--bg-subtle)] text-[var(--ink-tertiary)] border border-[var(--border-ledger)] rounded-xs">
                Insurer &amp; Govt
              </span>
            </NavLink>

            <NavLink
              to="/advisory"
              className={({ isActive }) =>
                `px-3 py-2.5 border-b-2 transition-colors flex items-center gap-1.5 ${
                  isActive
                    ? 'border-[var(--ink-primary)] text-[var(--ink-primary)] font-bold'
                    : 'border-transparent text-[var(--ink-secondary)] font-normal hover:text-[var(--ink-primary)] hover:border-[var(--border-strong)]'
                }`
              }
            >
              <span>Advisory</span>
              <span className="text-[10px] font-mono uppercase px-1 py-0.2 bg-stone-100 text-[var(--ink-secondary)] border border-[var(--border-ledger)] rounded-xs">
                Public
              </span>
            </NavLink>

            <NavLink
              to="/model-card"
              className={({ isActive }) =>
                `px-3 py-2.5 border-b-2 transition-colors text-[12px] text-[var(--ink-tertiary)] ${
                  isActive
                    ? 'border-[var(--ink-primary)] text-[var(--ink-primary)] font-bold'
                    : 'border-transparent font-normal hover:text-[var(--ink-primary)] hover:border-[var(--border-strong)]'
                }`
              }
            >
              Model Card
            </NavLink>
          </div>

          {/* Mobile Collapsible Navigation Button (360px viewport) */}
          <div className="flex sm:hidden items-center justify-between w-full py-2">
            <span className="text-[12px] font-medium text-[var(--ink-secondary)]">
              {location.pathname.startsWith('/analysis')
                ? 'Data Analysis'
                : location.pathname.startsWith('/policies')
                ? 'Policy Register'
                : location.pathname.startsWith('/advisory')
                ? 'Advisory (Public)'
                : 'Apply & Quote'}
            </span>

            <button
              type="button"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              aria-expanded={mobileMenuOpen}
              aria-controls="mobile-nav-menu"
              aria-label="Toggle navigation menu"
              className="p-1.5 border border-[var(--border-ledger)] bg-[var(--bg-subtle)] text-[var(--ink-primary)] rounded-xs focus-visible:outline-2 focus-visible:outline-[var(--accent-ochre)]"
            >
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                {mobileMenuOpen ? (
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                ) : (
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
                )}
              </svg>
            </button>
          </div>
        </div>

        {/* Mobile Dropdown Menu (Clean vertical stack for 360px viewport) */}
        {mobileMenuOpen && (
          <div
            id="mobile-nav-menu"
            className="sm:hidden border-t border-[var(--border-ledger)] py-2 space-y-1 bg-[var(--bg-surface)] text-[13px]"
          >
            <NavLink
              to="/apply"
              onClick={() => setMobileMenuOpen(false)}
              className={({ isActive }) =>
                `block px-3 py-2 border-l-3 transition-colors ${
                  isActive
                    ? 'border-[var(--ink-primary)] bg-[var(--bg-subtle)] font-bold text-[var(--ink-primary)]'
                    : 'border-transparent font-normal text-[var(--ink-secondary)]'
                }`
              }
            >
              Apply &amp; Quote
            </NavLink>

            <NavLink
              to="/policies"
              onClick={() => setMobileMenuOpen(false)}
              className={({ isActive }) =>
                `block px-3 py-2 border-l-3 transition-colors ${
                  isActive
                    ? 'border-[var(--ink-primary)] bg-[var(--bg-subtle)] font-bold text-[var(--ink-primary)]'
                    : 'border-transparent font-normal text-[var(--ink-secondary)]'
                }`
              }
            >
              <div className="flex items-center justify-between">
                <span>Policy Register</span>
                <span className="text-[10px] font-mono uppercase px-1 py-0.2 bg-[var(--bg-subtle)] text-[var(--ink-tertiary)] border border-[var(--border-ledger)] rounded-xs">
                  Insurer &amp; Govt
                </span>
              </div>
            </NavLink>

            <NavLink
              to="/analysis"
              onClick={() => setMobileMenuOpen(false)}
              className={() => {
                const isActive = location.pathname.startsWith('/analysis');
                return `block px-3 py-2 border-l-3 transition-colors ${
                  isActive
                    ? 'border-[var(--ink-primary)] bg-[var(--bg-subtle)] font-bold text-[var(--ink-primary)]'
                    : 'border-transparent font-normal text-[var(--ink-secondary)]'
                }`;
              }}
            >
              <div className="flex items-center justify-between">
                <span>Data Analysis</span>
                <span className="text-[10px] font-mono uppercase px-1 py-0.2 bg-[var(--bg-subtle)] text-[var(--ink-tertiary)] border border-[var(--border-ledger)] rounded-xs">
                  Insurer &amp; Govt
                </span>
              </div>
            </NavLink>

            <NavLink
              to="/advisory"
              onClick={() => setMobileMenuOpen(false)}
              className={({ isActive }) =>
                `block px-3 py-2 border-l-3 transition-colors ${
                  isActive
                    ? 'border-[var(--ink-primary)] bg-[var(--bg-subtle)] font-bold text-[var(--ink-primary)]'
                    : 'border-transparent font-normal text-[var(--ink-secondary)]'
                }`
              }
            >
              <div className="flex items-center justify-between">
                <span>Advisory</span>
                <span className="text-[10px] font-mono uppercase px-1 py-0.2 bg-stone-100 text-[var(--ink-secondary)] border border-[var(--border-ledger)] rounded-xs">
                  Public
                </span>
              </div>
            </NavLink>

            <NavLink
              to="/model-card"
              onClick={() => setMobileMenuOpen(false)}
              className={({ isActive }) =>
                `block px-3 py-2 border-l-3 text-[12px] text-[var(--ink-tertiary)] ${
                  isActive
                    ? 'border-[var(--ink-primary)] font-bold text-[var(--ink-primary)]'
                    : 'border-transparent font-normal'
                }`
              }
            >
              Model Card
            </NavLink>
          </div>
        )}
      </nav>

      {/* 3. Restricted View Label for Admin Pages (/analysis and /policies) */}
      {isInsurerAdminView && (
        <div className="bg-[var(--bg-subtle)] border-b border-[var(--border-ledger)] px-4 py-1 text-[11px] font-mono text-[var(--ink-secondary)]">
          <div className="max-w-7xl mx-auto flex items-center justify-between">
            <span className="uppercase tracking-wider font-semibold">
              Insurer and government view &mdash; Actuarial &amp; Portfolio Risk Intelligence
            </span>
            <span className="hidden sm:inline text-[var(--ink-tertiary)]">Internal Review Only</span>
          </div>
        </div>
      )}

      {/* 4. Persistent Funding Model Banner */}
      <aside
        aria-label="Funding Model Disclosure"
        className="bg-[var(--banner-bg)] border-b border-[var(--banner-border)] px-4 py-1.5 text-[12px] text-[var(--banner-text)]"
      >
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-2">
          <p>
            <span className="font-bold uppercase tracking-wide mr-1.5">Funding Model Notice:</span>
            Co-financing combines official scheme rules (e.g. PMFBY), linked programmes with assumed shares, and user-added custom schemes;
            farmer share is computed per selected schemes and guideline rules. Claims are simulated from a calibrated Weibull process;
            climate anomalies reflect observed NOAA data.
          </p>
          <span className="font-mono text-[11px] text-[var(--ink-tertiary)] hidden md:inline">
            Area-Level Rating (District &times; Crop)
          </span>
        </div>
      </aside>

      {/* 5. Main Content Container (96px+ left gutter on desktop for Help widget) */}
      <main id="main-content" tabIndex={-1} className="flex-1 max-w-7xl w-full mx-auto px-4 lg:pl-28 py-6 sm:py-8 pb-36 sm:pb-40 focus:outline-none">
        {children}
      </main>

      {/* 6. Ledger Archival Footer */}
      <footer className="border-t border-[var(--border-ledger)] bg-[var(--bg-surface)] py-6 px-4 text-[12px] text-[var(--ink-secondary)]">
        <div className="max-w-7xl mx-auto flex flex-col sm:flex-row justify-between items-center gap-3">
          <p>
            AgriRisk AI &middot; {meta.model_family} Risk Intelligence Model for empanelled insurers &amp; state departments.
          </p>
          <p className="text-[11px] text-[var(--ink-tertiary)]">
            Pilot Geography: {meta.districts.length} Rain-fed Districts, {meta.pilot_state}. Area-level risk only.
          </p>
        </div>
      </footer>

      {/* 7. Persistent Help Assistant Widget */}
      <HelpAssistant />
    </div>
  );
};
