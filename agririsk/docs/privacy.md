# AgriRisk AI - Privacy Architecture & Data Protection Statement

**Document Version:** 2.0.0  
**Effective Date:** 24 November 2026  
**Scope:** Academic Research Demonstration  

---

## 1. Context & Demonstration Purpose
AgriRisk AI is an academic research mini-project demonstrating actuarial modeling and PMFBY co-financing mechanics for agricultural crop insurance under climate anomalies (El Niño). It is not a commercial service.

> [!NOTE]
> Check India's Digital Personal Data Protection (DPDP) Act, 2023. This project is a limited academic demonstration and does not claim formal certification or full regulatory compliance under the Act.

---

## 2. Data Minimization & Field Inventory

| Field | Location | Purpose & Justification | Retention & Deletion |
| :--- | :--- | :--- | :--- |
| **Full Legal Name** | `users/{uid}` | Used to address the participant in the interface and header, and format demonstration policy schedules. | Deleted immediately on self-serve account deletion. |
| **Email Address** | Firebase Auth / `users/{uid}` | Authentication identifier and session credential. **Emails are unverified** (no email verification link is dispatched in this demo). Masked (`a***@gmail.com`) on insurer views. | Deleted immediately on account deletion. |
| **Age** | `users/{uid}` | Demographic record on user profile. **Strictly excluded from actuarial pricing**; premiums depend purely on climate hazards, crop, and PMFBY rules. | Deleted on account deletion. |
| **Gender** | `users/{uid}` | Demographic record on user profile (Female, Male, Other, Prefer not to say). Strictly visible only to the authenticated owner; never exposed in policy records or insurer views. **Strictly excluded from actuarial pricing**. | Deleted on account deletion. |
| **Mobile Number** | `users/{uid}` | Indian 10-digit mobile number (optional +91 prefix), stored unverified (labelled "Not verified") for applicant contact simulation. Strictly visible only to the authenticated owner; never visible to insurers or passed to AI chat context. | Deleted on account deletion. |
| **Preferred Language** | `users/{uid}` | UI localization and Help assistant response preference (`English`, `Hindi`, `Marathi`). | Deleted on account deletion. |
| **Land Record Reference** | `users/{uid}` | Gat / Survey number (max 40 chars plain text, escaped against XSS) or explicit declaration "No land record (tenant or shared holding)". Strictly visible only to the applicant; never passed to actuarial models. | Deleted on account deletion. |
| **Consent Record** | `users/{uid}` | Records `consent_at` (ISO timestamp) and `consent_text_version` (`v1.0`). Points to [`consent/v1.0.md`](file:///c:/Users/Jainav/OneDrive/Desktop/ty-a%20mini%20project/agririsk/consent/v1.0.md). | Deleted on account deletion. |

### Data Dropped in Compliance with Minimization Rules
- **Government ID Numbers (`id_type`, `id_last4`): DROPPED.** No Aadhaar, PAN, Voter ID, or passport data is collected or stored. Document upload is marked as future work.
- **Policy Demographic Snapshots (`age_band`): DROPPED.** Policy records store only underwriting terms, scheme IDs, and integer paise funding splits. Zero personal demographic data is copied to `policies`.

---

## 3. Storage, Region & Security Boundaries
- **Storage Layer:** Google Cloud Firestore in production mode (`rules_version = '2'`). Direct client write access is denied globally (`allow write: if false;`).
- **Residency Region:** `asia-south1` (Mumbai, India) to maintain geographic residency for Indian agricultural demo records.
- **Authentication:** Firebase Authentication manages password exchanges. Passwords never touch the FastAPI backend server.
- **Client Read Rules:** Authenticated users can read only their own profile document and their own policies (`resource.data.user_uid == request.auth.uid`). Insurer views access aggregate and masked data strictly via the FastAPI backend.

---

## 4. Self-Serve Account Deletion & Policy Anonymization
Users may delete their demo account at any time via `/account`:
1. The profile document in `users/{uid}` is permanently deleted via the Firebase Admin SDK.
2. The user record in Firebase Authentication is removed.
3. All policies previously issued by the user have their owner reference permanently severed (`user_uid = null`), retaining actuarial simulation history without any linking to personal identity.

---

## 5. Help Assistant & AI Explainability Privacy Filter
- The conversational Help assistant (powered by Gemini) operates under a zero-PII boundary.
- Real-time client and server sanitization strips emails and 10-digit Indian mobile numbers (`^[6-9]\d{9}$`) before prompts reach the LLM.
- Model context contains only actuarial figures (hazard ratios, quote terms, scheme parameters), never personal farmer data.

---

## 6. Language Translations & Disclosures
- Step 1 labels, banners, and consent notices are offered in English, Hindi, and Marathi.
- **Translation Disclosure:** Hindi and Marathi translations are machine-assisted and require review by a fluent speaker; they are not certified legal translations. An English fallback is always available.
