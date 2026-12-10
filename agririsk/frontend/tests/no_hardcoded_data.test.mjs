import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import os from 'node:os';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { fileURLToPath } from 'node:url';

const execFileAsync = promisify(execFile);
const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = path.resolve(__dirname, '..');
const SRC_DIR = path.join(FRONTEND_ROOT, 'src');
const DIST_DIR = path.join(FRONTEND_ROOT, 'dist');

function walkFiles(dir, ext) {
  const results = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...walkFiles(full, ext));
    } else if (entry.name.endsWith(ext)) {
      results.push(full);
    }
  }
  return results;
}

/**
 * Extract visible JSX text segments (`>...<`) and JSX attribute/expression string literals
 * excluding CSS className, style, SVG paths/viewBox, and HTML entities.
 */
function scanTsxHardcodedLiterals(content) {
  const issues = [];
  const lines = content.split(/\r?\n/);

  // Explicit small allowlist of architectural/mathematical identities (NOT data or model outputs)
  const ALLOWLIST_PATTERNS = [
    /^100(?:\.00?)?%$/, // Exact 100% / 100.0% conservation identity in tables/headers
    /^0%$/, // Zero floor on chart axis scale (e.g., 0% to N%)
    /₹0(?:\.00)?/, // Exact zero currency display ("₹0.00 (No farmer payment due)")
    /^February 2026$/i, // Historical archival date when NOAA transitioned ONI -> RONI
    /^0\.0%$/, // Exact zero baseline rate label when referencing 0%
    /^95%$/, // Statistical 95% confidence interval column header for model hazard ratios
    /Decision Step \{currentStep\} of \{APPLY_STEPS\.length\}/, // Built dynamically from step list
  ];

  const MONTHS_RE =
    /\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?|DJF|JFM|FMA|MAM|AMJ|MJJ|JJA|JAS|ASO|SON|OND|NDJ|Kharif|Rabi)\s+20\d{2}\b/i;
  const PCT_RE = /\b\d+(?:\.\d+)?%/g;
  const CURRENCY_RE = /[₹$]\s*\d[\d,]*(?:\.\d+)?/g;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('//') || trimmed.startsWith('/*') || trimmed.startsWith('*')) {
      continue;
    }
    // Skip Tailwind/CSS arbitrary utilities like w-[100%], max-w-[92%], style={{ left: '50%' }}
    const strippedLine = line
      .replace(/className=\{?[`"'][^`"'}]*[`"']\}?/g, '')
      .replace(/\b(?:max-w|min-w|w|max-h|min-h|h|left|right|top|bottom)-\[\d+(?:\.\d+)?%\]/g, '')
      .replace(/style=\{\{[^}]*\}\}/g, '')
      .replace(/domain=\{\[[^\]]*\]\}/g, '');

    // Check JSX inner text and template/string literals
    const checkMatch = (rawMatch, kind) => {
      const m = rawMatch.trim();
      if (!m) return;
      if (ALLOWLIST_PATTERNS.some((rx) => rx.test(m))) return;
      issues.push({ line: i + 1, kind, match: m, text: trimmed });
    };

    for (const m of strippedLine.matchAll(PCT_RE)) {
      checkMatch(m[0], 'percentage literal');
    }
    for (const m of strippedLine.matchAll(CURRENCY_RE)) {
      checkMatch(m[0], 'currency literal');
    }
    const myMatch = strippedLine.match(MONTHS_RE);
    if (myMatch) {
      checkMatch(myMatch[0], 'month/season-year literal');
    }
  }
  return issues;
}

test('JSX files contain no hardcoded percentages, currency amounts, or month-year literals outside allowlist', () => {
  const tsxFiles = walkFiles(SRC_DIR, '.tsx');
  assert.ok(tsxFiles.length > 0, 'Expected .tsx files in frontend/src');

  const allViolations = [];
  for (const filePath of tsxFiles) {
    const rel = path.relative(FRONTEND_ROOT, filePath);
    const content = fs.readFileSync(filePath, 'utf-8');
    const issues = scanTsxHardcodedLiterals(content);
    for (const iss of issues) {
      allViolations.push(`${rel}:${iss.line} [${iss.kind}] "${iss.match}" -> ${iss.text}`);
    }
  }

  assert.equal(
    allViolations.length,
    0,
    `Hardcoded literals found in JSX:\n${allViolations.join('\n')}`
  );
});

test('Production build bundle contains zero known hardcoded audit sample strings', () => {
  assert.ok(fs.existsSync(DIST_DIR), 'Run "npm run build" before running frontend tests');
  const jsFiles = walkFiles(path.join(DIST_DIR, 'assets'), '.js');
  assert.ok(jsFiles.length > 0, 'Expected built JS assets in dist/assets');

  const FORBIDDEN_SAMPLE_STRINGS = [
    'Q-PREVIEW-AKOLA',
    '967.71',
    '109.43',
    'MAM 2024',
    'MAM 2026',
    'Washim',
    'Chandrapur',
    'Tukaram Shinde',
    'तुकाराम शिंदे',
    'Maharashtra Drought Relief Scheme',
    'Agri-Corporate Sustainability Grant',
  ];

  const hits = [];
  for (const jsFile of jsFiles) {
    const bundle = fs.readFileSync(jsFile, 'utf-8');
    for (const needle of FORBIDDEN_SAMPLE_STRINGS) {
      if (bundle.includes(needle)) {
        hits.push(`${path.basename(jsFile)} contains forbidden sample string "${needle}"`);
      }
    }
  }

  assert.equal(hits.length, 0, `Forbidden sample strings in production bundle:\n${hits.join('\n')}`);
});

test('UI renders mocked /api/meta and /api/quote values instead of hardcoded strings', async () => {
  assert.ok(fs.existsSync(DIST_DIR), 'Run "npm run build" before running frontend tests');

  const chromeCandidates = [
    'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  ];
  const browserPath = chromeCandidates.find((p) => fs.existsSync(p));
  assert.ok(browserPath, 'Expected Chrome or Edge binary installed for headless DOM verification');

  const mockedMeta = {
    data_source: 'synthetic',
    model_version: '9.9.9-MOCK',
    pilot_state: 'MockStateAlpha',
    districts: ['MockDistrictOmega', 'MockDistrictBeta'],
    seasons: ['Kharif', 'Rabi'],
    crops: ['MockCropZeta'],
    crops_by_season: { Kharif: ['MockCropZeta'], Rabi: ['MockCropZeta'] },
    crop_maturity_days: { MockCropZeta: 99 },
    season_windows: {
      Kharif: { start_month: 6, start_day: 1, end_month: 10, end_day: 31, label: '1 June – 31 October' },
      Rabi: { start_month: 11, start_day: 1, end_month: 3, end_day: 31, label: '1 November – 31 March' },
    },
    off_season_window_label: '1 April – 31 May',
    sowing_window_limits: { max_days_ahead: 222, backtest_mode: false, max_oni_staleness_months: 4, max_oni_cache_staleness_months: 6 },
    quote_validity_days: 33,
    model_family: 'MockSurvivalModel',
    training_period_label: '2001–2025',
    temporal_holdout_train_label: '2001–2020',
    temporal_holdout_test_label: '2021–2025',
    spatial_holdout_train_districts: 9,
    spatial_holdout_test_districts: 3,
    assumptions: {
      loss_severity_pct: 77.0,
      loading_pct: 33.0,
      parameter_uncertainty_band_pct: 90,
      farmer_cap_enabled: false,
      farmer_cap_per_acre_inr: 444.0,
      farmer_min_share_percent: 2.0,
      funding_gov_default_pct: 70.0,
      funding_private_default_pct: 20.0,
      instalment_rate_default_pct: 5.0,
      instalment_rate_cap_pct: 12.0,
      instalment_n_default: 3,
      naive_baseline_loss_ratio_pct: 8.8,
      vulnerability_window_days: 'Days 44 to 88',
      dgp_version: '9.0.0',
      dgp_shape_rho: 1.5,
      dgp_scale_lambda: 0.0002,
    },
    risk_tiers: [
      { tier: 1, code: 'Tier 1', label: 'Tier 1: MockStandard', short_label: 'MockStandard', min_multiplier: null, max_multiplier: 1.2, legacy_prob_cutoff_pct: 10, description: 'Mock Tier 1' },
      { tier: 2, code: 'Tier 2', label: 'Tier 2: MockElevated', short_label: 'MockElevated', min_multiplier: 1.2, max_multiplier: 1.5, legacy_prob_cutoff_pct: 18, description: 'Mock Tier 2' },
      { tier: 3, code: 'Tier 3', label: 'Tier 3: MockHigh', short_label: 'MockHigh', min_multiplier: 1.5, max_multiplier: null, legacy_prob_cutoff_pct: 25, description: 'Mock Tier 3' },
    ],
    validation: {
      area_acres: { min: 0.5, max: 100.0, default: 5.0 },
      sum_insured_per_acre_inr: { min: 10000, max: 100000, default: 30000 },
      instalments: { min: 1, max: 12, default: 3 },
      interest_rate_pct: { min: 0, max: 12, default: 5 },
      custom_scheme_share_pct: { min: 0.1, max: 100 },
      custom_scheme_name_len: { min: 3, max: 60 },
      age: { min: 18, max: 100 },
      password_len: { min: 10, max: 128 },
      full_name_len: { min: 2, max: 80 },
      land_ref_max_len: 40,
      no_land_record_value: 'No land record (tenant or shared holding)',
      consent_version: 'v1.0',
      languages: ['English', 'Hindi', 'Marathi'],
      genders: ['Female', 'Male', 'Other', 'Prefer not to say'],
      what_if_portfolio_size: { min: 1, max: 50000, default: 100 },
      what_if_sum_insured_inr: { min: 100000, max: 5000000000, default: 45000000 },
      assistant_max_chars: 1000,
    },
    climate_banner: {
      latest_observed_oni: 3.14,
      latest_observed_oni_period: 'OND 2099',
      latest_observed_oni_status: 'observed',
      current_enso_phase: 'El Niño',
      default_season_label: 'Kharif 2099',
      enso_el_nino_threshold: 0.5,
      enso_la_nina_threshold: -0.5,
      oni_source_label: 'Mocked NOAA CPC Test Source',
    },
    scenarios: [
      { key: 'neutral', name: 'Neutral', label: 'Mock Neutral (ONI 0.0)', lagged_oni: 0.0, antecedent_rf_dev_pct: 0.0, description: 'Mock neutral' },
      { key: 'moderate', name: 'Moderate El Niño', label: 'Mock Moderate (ONI +1.0)', lagged_oni: 1.0, antecedent_rf_dev_pct: -10.0, description: 'Mock moderate' },
      { key: 'strong', name: 'Strong El Niño', label: 'Mock Strong (ONI +2.0)', lagged_oni: 2.0, antecedent_rf_dev_pct: -20.0, description: 'Mock strong' },
    ],
    financing_term_options: [1, 2, 3],
    financing_rate_options: [{ rate_pct: 5.0, label: '5.0% Mock Rate' }],
    statuses: ['Active', 'Matured', 'Claimed'],
    helplines: { pmfby: '14447', kisan_call_centre: '1800-180-1551', crisis_distress: '14416' },
    demo_account_label: 'Mock Demo Applicant Label',
  };

  const mockedAdvisory = {
    data_source: 'synthetic',
    model_version: '9.9.9-MOCK',
    district: 'MockDistrictOmega',
    crop: 'MockCropZeta',
    season: 'Kharif',
    current_enso_phase: 'El Niño',
    current_oni_anomaly: 3.14,
    climate_hazard_level: 'Severe',
    estimated_crop_failure_risk_pct: 41.2,
    critical_vulnerability_window_days: 'Days 44 to 88',
    agronomic_recommendations: ['Mock advice item one'],
    recommendation_details: [{ text: 'Mock advice item one', source: 'Mock Source Ref' }],
    advisory_notice: 'Mock advisory notice',
  };

  const mimeMap = {
    '.html': 'text/html; charset=utf-8',
    '.js': 'application/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
  };

  const server = http.createServer((req, res) => {
    const urlPath = (req.url || '/').split('?')[0];
    if (urlPath === '/api/meta') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(mockedMeta));
      return;
    }
    if (urlPath === '/api/auth/me') {
      res.writeHead(401, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ detail: 'Not authenticated' }));
      return;
    }
    if (urlPath.startsWith('/api/advisory/')) {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify(mockedAdvisory));
      return;
    }
    if (urlPath === '/api/portfolio/risk') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({
        data_source: 'synthetic',
        model_version: '9.9.9-MOCK',
        state: 'MockStateAlpha',
        season: 'Kharif',
        current_enso_phase: 'El Niño',
        current_oni_anomaly: 3.14,
        oni_period: 'OND 2099',
        total_portfolio_units: 777,
        total_sum_insured_crore: 123.45,
        total_baseline_claims: 12.3,
        total_current_claims: 45.6,
        overall_claim_surge_pct: 88.8,
        district_rankings: [],
        survival_curves: [],
        crop_benchmarks: [],
      }));
      return;
    }

    if (urlPath === '/api/what-if') {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({
        data_source: 'synthetic',
        model_version: '9.9.9-MOCK',
        district: 'MockDistrictOmega',
        crop: 'MockCropZeta',
        scenario_applied: 'Mocked Climate Shock',
        reserve_requirement: {
          point_estimate_lakh: 876.0,
          point_estimate_crore: 8.76,
          ci_80_lower_lakh: 765.0,
          ci_80_upper_lakh: 987.0,
          ci_80_lower_crore: 7.65,
          ci_80_upper_crore: 9.87,
        },
        naive_baseline_comparison: {
          naive_baseline_loss_ratio_pct: 8.8,
          naive_baseline_reserve_crore: 3.21,
          reserve_gap_crore: 5.55,
          under_reserved_pct: 44.4,
        },
        temporal_windows: [
          { window_days: 'Days 1-30', start_day: 1, end_day: 30, expected_claims: 12.34, expected_payout_lakh: 55.55, expected_payout_crore: 0.556 },
        ],
        representative_survival_curve: [],
      }));
      return;
    }

    const candidate = path.join(DIST_DIR, urlPath === '/' ? 'index.html' : urlPath);
    const fileToServe = fs.existsSync(candidate) && fs.statSync(candidate).isFile()
      ? candidate
      : path.join(DIST_DIR, 'index.html');
    const ext = path.extname(fileToServe);
    res.writeHead(200, { 'Content-Type': mimeMap[ext] || 'application/octet-stream' });
    fs.createReadStream(fileToServe).pipe(res);
  });

  await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
  const addr = server.address();
  const baseUrl = `http://127.0.0.1:${addr.port}`;
  const tmpProfileDir1 = fs.mkdtempSync(path.join(os.tmpdir(), 'agririsk-dom1-'));
  const tmpProfileDir2 = fs.mkdtempSync(path.join(os.tmpdir(), 'agririsk-dom2-'));

  try {
    const [{ stdout: advDom }, { stdout: scenDom }] = await Promise.all([
      execFileAsync(browserPath, [
        '--headless=new',
        '--no-sandbox',
        '--disable-gpu',
        `--user-data-dir=${tmpProfileDir1}`,
        '--virtual-time-budget=2500',
        '--dump-dom',
        `${baseUrl}/advisory`,
      ]),
      execFileAsync(browserPath, [
        '--headless=new',
        '--no-sandbox',
        '--disable-gpu',
        `--user-data-dir=${tmpProfileDir2}`,
        '--virtual-time-budget=2500',
        '--dump-dom',
        `${baseUrl}/analysis/scenarios`,
      ]),
    ]);

    assert.ok(advDom.includes('MockDistrictOmega'), 'Rendered DOM must include mocked district from /api/meta');
    assert.ok(advDom.includes('MockCropZeta'), 'Rendered DOM must include mocked crop from /api/meta');
    assert.ok(advDom.includes('+3.14'), 'Rendered DOM must include mocked ONI anomaly +3.14 from /api/meta');
    assert.ok(advDom.includes('OND 2099'), 'Rendered DOM must include mocked ONI period OND 2099 from /api/meta');
    assert.ok(advDom.includes('Kharif 2099'), 'Rendered DOM must include mocked default season Kharif 2099');
    assert.ok(advDom.includes('v9.9.9-MOCK'), 'Rendered DOM must include mocked model version 9.9.9-MOCK');
    assert.ok(advDom.includes('MockStateAlpha'), 'Rendered DOM must include mocked pilot state from /api/meta');
    assert.ok(advDom.includes('Days 44 to 88'), 'Rendered DOM must include mocked advisory vulnerability window');
    assert.ok(!advDom.includes('Washim') && !advDom.includes('Chandrapur'), 'Rendered DOM must not contain old hardcoded districts');

    assert.ok(scenDom.includes('Mocked Climate Shock'), 'Scenario Lab must display mocked scenario name');
    assert.ok(scenDom.includes('90% Reserving Band'), 'Scenario Lab must display mocked band % (90%) from /api/meta');
    assert.ok(scenDom.includes('77% empirical loss severity'), 'Scenario Lab must display mocked loss severity 77% from /api/meta');
    assert.ok(scenDom.includes('8.76'), 'Scenario Lab must display mocked reserve 8.76 Cr from /api/what-if');
    assert.ok(scenDom.includes('44.4%'), 'Scenario Lab must display mocked shortfall 44.4% from /api/what-if');
    assert.ok(scenDom.includes('Mock Moderate (ONI +1.0)'), 'Scenario Lab dropdown must display mocked scenario option from /api/meta');
  } finally {
    server.close();
    fs.rmSync(tmpProfileDir1, { recursive: true, force: true });
    fs.rmSync(tmpProfileDir2, { recursive: true, force: true });
  }
});
