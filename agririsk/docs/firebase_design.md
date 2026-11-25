# AgriRisk AI: Firebase Architecture, Personal Details & Restructured 5-Step Flow

**Document Version:** 2.0.0  
**Status:** Approved by User with Revisions  
**Project:** AgriRisk AI (Academic Research Demonstration)  
**Firebase Project ID:** `agririsk-miniproject`  

---

## 1. Defect Root Causes & Verification Matrix

| Defect | Root Cause | Exact Resolution | Test Verification |
| :--- | :--- | :--- | :--- |
| **a) Repeated "Observed Observed ONI" in Header** | `ApplyQuote.tsx` passed `quote?.oni_period_note` (`"Observed ONI (MAM 2024) strictly prior to sowing date"`) to `AppShell.tsx`, which prefixed another `"Observed "`. | Backend API returns structured distinct fields: `oni_value` (+0.77), `oni_period` ("MAM 2024"), `oni_period_months` ("March-May"), `oni_status` ("observed"), and `oni_period_note`. Header displays: `ONI +0.77 °C, MAM 2024 (observed)`. Baseline panel renders `Observation Month: MAM 2024 (March-May)`. Explanatory note moved to tooltip. | Unit & Playwright test verifying header text contains no duplicated words. |
| **b) Stale-ONI Notice Wording & NOAA CPC Cache** | `AppShell.tsx` interpolated the entire long note into the staleness pill. `data/raw/oni.txt` is the real NOAA CPC table (922 lines through ASO 2026). Stale notice repeated phrases. | Formatted strictly as: `ONI data is N months old (latest: MAM 2024)`. Quote endpoint enforces `max_oni_staleness_months` (raises `StaleDataError` if exceeded). Added `make refresh-oni` target in Makefile. | Unit test verifying staleness error threshold and exact banner string format. |
| **c) Hardcoded Season Label ("Kharif 2024")** | `ApplyQuote.tsx` fell back to `${season} 2024` rather than parsing the user's selected `sowingDate`. | Season and year dynamically derived from `sowingDate`: June–October maps to `Kharif <Year>`, October–March maps to `Rabi <Year>`. Changing sowing date dynamically updates both season badge and calendar year. | Test checking sowing date `2026-06-20` yields `Kharif 2026` and `2026-11-10` yields `Rabi 2026`. |
| **d) Orange Box Outlining Main Content** | `index.css` set `*:focus-visible { outline: 2px solid var(--accent-ochre); }`. When route changes or skip-links focused `<main id="main-content" tabIndex={-1}>`, the entire `<main>` container drew a 2px burnt-ochre box. | Neutralized outline on non-interactive containers via `[tabindex="-1"]:focus { outline: none !important; }`. Programmatic route focus targets page `<h1>` heading with no visible outline, preserving focus rings strictly on interactive controls. | Playwright screenshot verification confirming zero outline on content container. |
| **e) Step Indicator ("Decision step N of 4")** | Header and step progress components referenced 4 steps. | Updated to "Decision step N of 5" across all components, indicator pills, and Help assistant starter questions. | Test checking step indicator renders "Step N of 5" for all steps 1–5. |

---

## 2. Restructured 5-Step Flow Architecture

```
[ Step 1: Personal Details ] ──► [ Step 2: Holding Details ] ──► [ Step 3: Risk & Premium ]
   • Firebase Client Auth          • District, Crop, Acreage       • Cox PH Hazard Ratio
   • Profile & Language            • Sowing Date, Sum Insured      • Actuarial Gross Premium
   • Versioned Demo Consent        • Sowing-Derived Season         • Relative Risk Tier
                                                                          │
                                                                          ▼
[ Step 5: Funding & Instalments ] ◄───────────────────────── [ Step 4: Choose Schemes ]
   • Scheme Co-Financing Split                                 • PMFBY Guidelines
   • Centre / State / Sponsor Breakdown                        • Proposed Fixed-Share Brackets
   • Monthly Amortisation Schedule                             • Dynamic Akola/Soybean Filter
   • One-Click Atomic Policy Issuance                          • Custom Sponsor Additions
   • Server Public Policy ID (AGR-YYYY-XXXXXX)
```

---

## 3. Step 1: Personal Details Form Specification

Designed in the editorial field-ledger aesthetic, divided into clear fieldset groups:

### Group A: Account (Firebase Client Auth)
- **Sign in / Create Account Toggle**: Smooth toggle between sign-in and account creation.
- **Full Name**: 2–80 characters, Unicode letters and marks (`\p{L}\p{M}`), spaces, dots, hyphens, apostrophes (Devanagari names e.g. `तुकाराम शिंदे` fully supported).
- **Email**: Lowercased, valid email format.
- **Password**: 10–128 characters, show/hide toggle, accessible text checklist, `autocomplete="new-password"`.
- **Confirm Password**: Validated against password.
- **Authentication Handshake**: Password validation is performed directly by the Firebase Authentication client SDK against console password policy rules (min length 10); raw passwords never touch the FastAPI backend.
- **Signed-in State**: If the user is already authenticated via Firebase Auth, account credentials fields are hidden and replaced with: `"Signed in as <name> (<email>)"` plus a `"Sign out"` button, prefilling Groups B & C from Firestore.

### Group B: Farmer Profile
- **Age**: Integer, range 18–100 (17 and 101 strictly rejected).
- **Gender**: Single select dropdown (`Female`, `Male`, `Other`, `Prefer not to say`; optional).
- **Mobile Number**: Optional Indian 10-digit mobile starting with 6–9, optional `+91` prefix. Stored unverified with clear badge `"Not verified"`.
- **Preferred Language**: Single select (`English`, `Hindi`, `Marathi`). Drives localized Help assistant responses and advisory notices.

### Group C: Land Reference & Data Minimization
- **Data Minimization Decision**: In accordance with user feedback, **ID fields (`id_type`, `id_last4`) are DROPPED entirely** from the project to eliminate unnecessary collection of simulated identity numbers.
- **Land Record Reference**: Optional Gat / Survey number, max 40 characters plain text, sanitized and escaped against XSS.

### Group D: Demo Consent & Notice
- **Consent Checkbox (Required)**: Points to versioned consent file [`consent/v1.0.md`](file:///c:/Users/Jainav/OneDrive/Desktop/ty-a%20mini%20project/agririsk/consent/v1.0.md): *"I understand this is an academic research demonstration using simulated data and I consent to store these details for this demo."*
- **Recorded Metadata**: `consent_at` (ISO UTC timestamp) and `consent_text_version` (`"v1.0"`).
- **Banner**: *"Demonstration only. Use test details and do not reuse a real password."*

---

## 4. Firestore Document Models & Security Rules

### Document Shapes

#### `users/{uid}`
```json
{
  "uid": "FIREBASE_UID_STRING",
  "name": "तुकाराम शिंदे",
  "email": "tukaram@example.com",
  "age": 42,
  "gender": "Male",
  "mobile": "+919876543210",
  "preferred_language": "Marathi",
  "land_ref": "Gat No. 142/B",
  "consent_at": "2026-11-24T18:00:00Z",
  "consent_text_version": "v1.0",
  "created_at": "2026-11-24T18:00:00Z"
}
```
*Note: `role` is REMOVED from `users/{uid}`. Authorization role is determined exclusively by the verified token's custom claims (`decoded_token.get("role")`).*

#### `policies/{public_policy_id}`
```json
{
  "public_policy_id": "AGR-2026-K9P2X4",
  "policy_id": "POL-B7C91E4F",
  "user_uid": "FIREBASE_UID_STRING",
  "district": "Akola",
  "crop": "Soybean",
  "season": "Kharif",
  "year": 2026,
  "area_acres": 5.0,
  "total_sum_insured_inr": 15000000,
  "gross_premium_inr": 1400000,
  "farmer_premium_inr": 50000,
  "govt_premium_inr": 930000,
  "private_premium_inr": 420000,
  "centre_premium_inr": 465000,
  "state_premium_inr": 465000,
  "shares_in_paise": {
    "gross": 1400000,
    "farmer": 50000,
    "govt": 930000,
    "private": 420000,
    "centre": 465000,
    "state": 465000
  },
  "scheme_snapshot": {
    "government_scheme_id": "PMFBY",
    "government_scheme_name": "Pradhan Mantri Fasal Bima Yojana (PMFBY)",
    "private_scheme_id": "P1",
    "private_scheme_name": "Private Sponsor P1"
  },
  "status": "Active",
  "issued_at": "2026-11-24T18:00:00Z",
  "model_version": "0.2.0",
  "data_source": "synthetic"
}
```
*Note: `age_band` snapshot has been DROPPED from policies. Policies contain strictly underwriting terms, scheme snapshot, and paise shares. Zero PII is copied to policies.*

### Firestore Security Rules (`firestore.rules`)
```javascript
rules_version = '2';
service cloud.firestore {
  match /databases/{database}/documents {
    // Client SDK direct writes are DENIED globally.
    // All mutations execute via FastAPI backend using Firebase Admin SDK.
    match /{document=**} {
      allow write: if false;
    }

    // Owner-only read access on user profiles.
    match /users/{userId} {
      allow read: if request.auth != null && request.auth.uid == userId;
    }

    // Owner-only read access on policies.
    // Insurer access CANNOT read Firestore directly from the browser;
    // all insurer views proxy through FastAPI, which enforces email masking.
    match /policies/{policyId} {
      allow read: if request.auth != null && resource.data.user_uid == request.auth.uid;
    }

    // Public catalog custom schemes readable by authenticated users
    match /custom_schemes/{schemeId} {
      allow read: if request.auth != null;
    }
  }
}
```

---

## 6. Orphan Account Lifecycle & Browser Privacy

1. **Orphan Account Problem & Resolution**:
   - When a user creates an account via Firebase Auth in the browser, if the subsequent `PUT /profile` call fails or is aborted:
   - The user is signed in to Firebase Auth but has no profile document in Firestore.
   - The frontend detects `profileMissing: true` and forcibly routes the user to **Step 1 (Groups B to D)**.
   - The user cannot navigate to Step 2 through 5.
   - If `POST /quote` or `POST /policies` is invoked by an orphan account, the backend raises `409 Conflict` with error code `PROFILE_REQUIRED` or `CONSENT_REQUIRED`.
2. **Sign-Out & Privacy in the Browser**:
   - On sign-out or token expiry, the application resets all in-memory React state: form values, active quote, and navigation progress, returning to Step 1.
   - In-memory token refresh executes silently via the Firebase Auth listener without discarding in-progress inputs.
   - **Zero PII in Storage**: Neither name, email, mobile, nor policy terms are ever written to `localStorage`, `sessionStorage`, or URL search parameters.

---

## 7. Strict Data Minimization & Actuarial Isolation

1. **Pricing Isolation Invariant**: The actuarial pricing engine (`backend/ml/rating.py`, `backend/pricing/quote.py`, `backend/pricing/funding.py`) **strictly does not accept or read** age, gender, mobile, or land reference. Premiums depend exclusively on climate hazard ($M_i$), actuarial baseline, district rainfall deviations, sum insured, crop, and official PMFBY subsidy rules.
2. **Regression Contract Test**: `test_actuarial_profile_isolation()` verifies that varying age, gender, mobile, or land ref produces identical gross premiums, risk tiers, and funding splits down to the single paisa.
3. **Help Assistant & Chat PII Sanitization**: Real-time regex sanitizes emails and 10-digit Indian mobile numbers (`^[6-9]\d{9}$`) before prompts or logs reach Gemini or server storage.
4. **ID Secrecy**: Policy lookups for unauthorized or unauthenticated requests return `404 Not Found` (never `403 Forbidden`).

---

## 8. Test Plan (Executed Against Firebase Emulator Suite)

All tests verify that emulator host environment variables (`FIREBASE_AUTH_EMULATOR_HOST`, `FIRESTORE_EMULATOR_HOST`) are set and abort immediately if missing:
- **Emulator Security Rules Tests**: Direct client write to `users` or `policies` denied; client read of another user's document denied; insurer-claim account cannot read Firestore directly; changing a role field in a document has no effect.
- **Orphan Account Tests**: Profile-missing user receives 409 on `/quote` and `/policies` and is constrained to Step 1.
- **Browser Privacy Tests**: Sign-out clears all in-memory state; no PII in URL or storage.
- **Unicode & Devanagari Round-Trip**: Devanagari names (e.g. `तुकाराम शिंदे`) persist and round-trip through Firestore without character distortion.
- **Account Deletion Test**: Deletes user profile and anonymizes associated policies (`user_uid` set to `null`), leaving zero personal data behind.
