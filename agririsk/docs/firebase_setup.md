# AgriRisk AI - Firebase Setup & Production Configuration Guide

**Project ID:** `agririsk-miniproject`  

## 1. Authentication Configuration
1. **Sign-In Method**: Enable **Email/Password** provider in the Firebase Console (`Authentication > Sign-in method`).
2. **Password Policy**:
   - Enable Password Policy in the Firebase Console (`Authentication > Settings > User actions`).
   - Configure **Minimum password length: 10 characters**.
   - Note: The FastAPI backend never intercepts, inspects, or validates raw passwords. All authentication exchanges happen directly between the browser client SDK and Firebase Authentication endpoints. The frontend checklist is an accessible UX convenience.
3. **Email Verification**: Left disabled for this academic research demonstration. All user accounts are considered unverified email accounts.
4. **Authorized Domains**: Limit authorized domains to `localhost`, `127.0.0.1`, and your production domain. Remove default Firebase hosting domains if unused.

## 2. Web API Key & Security Restrictions
In Google Cloud Console (`APIs & Services > Credentials`):
1. Select the auto-generated Web Client Key for `agririsk-miniproject`.
2. Apply **HTTP Referrer Restrictions**:
   - `http://localhost:5173/*`
   - `http://127.0.0.1:5173/*`
3. Apply **API Restrictions**:
   - Restrict to `Identity Toolkit API` (Firebase Authentication) and `Token Service API`.

## 3. Firestore Configuration
1. Create Cloud Firestore in **Production Mode** (default deny client read/write).
2. Choose database region: `asia-south1` (Mumbai, India) to maintain data residency for Indian agricultural records.
3. Security Rules: Deploy [`firestore.rules`](file:///c:/Users/Jainav/OneDrive/Desktop/ty-a%20mini%20project/agririsk/firestore.rules) using:
   ```bash
   firebase deploy --only firestore:rules
   ```
4. Confirm old test-mode rules are deleted:
   ```bash
   firebase firestore:rules get
   ```

## 4. Service Account Credentials (Admin SDK)
1. Generate a new private key in Firebase Console (`Project settings > Service accounts > Generate new private key`).
2. **STORE OUTSIDE THE GIT REPOSITORY**: Save the JSON file in your secure system directory (e.g. `~/.credentials/agririsk-firebase-adminsdk.json` or pass via environment variable `FIREBASE_SERVICE_ACCOUNT_JSON`).
3. Set the environment variable:
   ```bash
   export GOOGLE_APPLICATION_CREDENTIALS="C:/path/outside/repo/agririsk-firebase-adminsdk.json"
   ```
4. Never commit or print the service account key.

## 5. Local Emulator Suite Setup
For deterministic offline testing:
```bash
# Start Auth and Firestore emulators
make dev-emulators
```
- Auth Emulator: `127.0.0.1:9099`
- Firestore Emulator: `127.0.0.1:8080`
- Emulator UI: `127.0.0.1:4000`
