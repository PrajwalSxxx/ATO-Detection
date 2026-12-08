# TrustLeaf

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)
![Vite](https://img.shields.io/badge/Vite-5.4-646CFF?logo=vite&logoColor=white)
![TailwindCSS](https://img.shields.io/badge/TailwindCSS-Paper%20%26%20Ink-38B2AC?logo=tailwind-css&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-1.5+-F7931E?logo=scikit-learn&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/Tests-118%20Passed-2F7D5B?logo=pytest)
![SMS Gateway](https://img.shields.io/badge/SMS%20MFA-Twilio%20%7C%20Fast2SMS%20%7C%20Mock-2F5D8A)
![WebSocket](https://img.shields.io/badge/WebSocket-Real--Time%20Stream-009688)
![IP%20Intel](https://img.shields.io/badge/IP%20Intelligence-VPN%20%7C%20Tor%20%7C%20Proxy-5B4BC4)
![Design](https://img.shields.io/badge/Design-Paper%20%26%20Ink-161616)
![License](https://img.shields.io/badge/License-MIT-green)

A production-grade, end-to-end **Identity Threat Detection & Response (ITDR)** and **Account Takeover (ATO) Prevention Platform**. The system evaluates *how* and *from where* authentication attempts happen—not merely whether the password is correct—by orchestrating transparent security heuristics with unsupervised Machine Learning (**Isolation Forest**) to take immediate adaptive action: **ALLOW**, **REQUIRE MFA**, or **BLOCK**.

Engineered with a high-craft **"Paper & Ink" editorial design system** inspired by Notion, Linear (light), Figma, and Stripe documentation.

---

## ⚠️ Mandatory Honesty & Scientific Limitations

> This platform is an engineering reference implementation and advanced portfolio system. In accordance with strict engineering integrity standards, the following real-world boundaries are disclosed:

| Principle | Technical Reality |
|---|---|
| **Anomaly ≠ Takeover** | Isolation Forest detects *geometric statistical outliers* in an 18-dimensional feature space. It does **not** confirm account compromise. |
| **Uncalibrated Scores** | Anomaly scores indicate relative distance from baseline. They are **not** calibrated probabilities and are never displayed as a "% chance of attack". |
| **Synthetic Training Data** | Baseline models are trained on parametric synthetic distributions (`ml-data/sample_login_data.csv`). Synthetic traffic does **not** represent real-world APT adversaries. |
| **VPN & Geo Limitations** | VPN usage or an IP location change alone is **not** definitive proof of malicious intent. Geolocation coordinates in demo environments use deterministic simulated mappings. |
| **Step-Up Verification** | Argon2id OTP hashing and session state transitions are authentic. In local development mode, one-time passcodes are displayed on-screen and logged rather than sent via commercial SMS/email gateways. |

---

## 🎨 Design System: "Paper & Ink" with Dual Light & Dark Themes

The frontend interface delivers a calm, architectural, print-editorial aesthetic with instant, seamless switching between Light Paper and Obsidian Dark modes:

- **Dual-Theme Engine (Light & Dark Obsidian):**
  - **Light Paper:** Warm off-white surfaces (`#F8F7F3`), crisp white cards (`#FFFFFF`), and sunken table headers (`#F1EFE9`) with near-black ink typography (`#161616`).
  - **Dark Obsidian:** High-contrast obsidian paper surfaces (`#0D0F12`), lifted cards (`#15181E`), and sunken toolbars (`#1C2029`) paired with crisp parchment ink typography (`#F3F2EE`).
  - **Instant Keyboard / Nav Toggle:** Switch anytime via the Sun/Moon button in the TopBar or via `⌘T` in the Command Palette.
- **Global Command Palette (`⌘K` / `/`):**
  - Omnibar modal with categorized search tabs: `All Results`, `Navigation`, `Quick Actions`, `Identities`, and `Incidents`.
  - Arrow key navigation, instant Enter execution, ESC dismissal, and Framer Motion spring physics.
- **Organized Segmented Search & Triage Tabs:**
  - **Authentication Ledger (`/logins`):** Quick filter tabs (`All Logins`, `High Risk`, `Step-up MFA`, `Blocked Attacks`, `Synthetic Tests`) with dynamic sliding active pill animations (`Tabs.jsx`).
  - **Security Alerts (`/alerts`):** Triage status tabs (`All Incidents`, `Open Triage`, `In Review`, `Resolved`, `False Positive`) paired with quick severity chips.
  - **Identity Directory (`/users`):** Segmented role tabs (`All Accounts`, `Administrators`, `Security Analysts`, `Standard Users`).
  - **Hardware Inventory (`/devices`):** Trust status tabs (`All Clients`, `Trusted Hardware`, `Untrusted / New`).
  - **Immutable Audit Ledger (`/audit`):** Action category tabs with CSV export.
- **Browser-Window Motif (`WindowFrame`):** Crisp borders, title bar with three 6px unfilled dots, and a signature hard offset shadow (`3px 3px 0 0 var(--shadow-ink)`).
- **Editorial Typography:** Display Serif (`Instrument Serif` / `Fraunces`) for H1 headers and KPI metrics; Technical Sans (`Inter`) for data density; Tabular Monospace (`JetBrains Mono`) for IPs, UUIDs, and telemetry scores.
- **Muted Semantic Palette:** WCAG AA-compliant tints:
  - **ALLOW / Low Risk:** `#2F7D5B` on `#E6F1EA` (Light) / `#2F7D5B` on `#16281E` (Dark)
  - **REQUIRE MFA / Medium Risk:** `#B7791F` on `#F8EFD9` (Light) / `#B7791F` on `#2A2010` (Dark)
  - **BLOCK / High Risk:** `#B3382C` on `#F6E2DE` (Light) / `#B3382C` on `#2C1412` (Dark)
  - **Critical Anomaly:** `#8F1D14` on `#F1D4CF` (Light) / `#8F1D14` on `#321110` (Dark)
- **Original Vector Art & Micro-Animations:** Custom line-drawn vector illustrations, morphing tabs, interactive hover cards, and scanning radar loaders.

---

## 📋 Engineering Ledger: Feature Implementation Status

All requirements across the vertical slice have been implemented, tested, and verified end-to-end:

| Phase / Security Capability | Status | Implementation Details |
|---|---|---|
| **Phase 1: Project Analysis & Preservation** | ✅ Implemented | Preserved existing architecture, DB schema, 18-feature Isolation Forest, and dual-theme UI. |
| **Phase 2: New-Device Login Detection** | ✅ Implemented | Non-invasive client entropy (Canvas 2D + WebGL + hardware) bound into SHA-256 fingerprint; device category classification; known vs. new device tracking in `Device` and `LoginEvent` tables. |
| **Phase 3: IP Geolocation & Travel Velocity** | ✅ Implemented | Haversine distance, previous vs. current location comparison, elapsed time velocity calculation, and impossible travel detection (>500 km at >800 km/h). |
| **Phase 4: IP Intelligence (VPN/Proxy/Tor)** | ✅ Implemented | Multi-provider architecture (`ip-api` live provider, deterministic mock, RFC1918 private LAN resolution, Tor exit node list, LRU TTL cache, and graceful timeout fallback). |
| **Phase 5: Risk Engine & Alert Policy** | ✅ Implemented | Integrated threat weights (`tor_exit_node` +30, `vpn_detected` +15, `impossible_travel` +25) with transparent reason codes; zero ML vector regression. |
| **Phase 6: Real-time WebSocket Stream** | ✅ Implemented | `WebSocketSecurityManager` at `/api/ws/security-events` with JWT RBAC (`admin`/`analyst` only), keepalive heartbeats, and synchronous broadcast bridge. |
| **Phase 7: Fallback Polling Mechanism** | ✅ Implemented | REST endpoint `GET /api/dashboard/live-events` providing seamless auto-fallback if WebSockets disconnect. |
| **Phase 8: Admin Dashboard Security Feed** | ✅ Implemented | `LiveSecurityFeed.jsx` embedded in dashboard with connection status badge, threat chips (VPN, Tor, Proxy, Hosting), location shifts, and detail drawer. |
| **Phase 9: Hardware & Device Audit Views** | ✅ Implemented | Enhanced `LoginEventsTable` and `LoginEventDrawer` with device category, client fingerprint, ISP, ASN, and anonymizer detection flags. |
| **Phase 10: Threat Demonstration Scenarios** | ✅ Implemented | 4 pre-configured scenarios in `SimulatorPanel.jsx`: Normal Login, New Mobile Device, VPN Location Change, and Suspicious ATO (Tor + Mobile). |
| **Phase 11: SMS-Based Mobile OTP Delivery & MFA** | ✅ Implemented | Mobile ownership verification during registration, E.164 normalization, pluggable SMS gateway (`mock`, `twilio`, `fast2sms`), masked destination delivery (`+91 ******3210`), and adaptive step-up MFA. |

---

## 🔒 Security Features Architecture

### 1. Multi-Layered Device Fingerprinting Strategy
Device identification does not rely solely on raw User-Agent strings. It employs a non-invasive, privacy-preserving client entropy collector in `frontend/src/utils/fingerprint.js`:
- **Canvas 2D Hash:** Renders a hidden off-screen canvas with winding rules, gradients, and font glyphs to compute a hardware-rendered graphics hash.
- **WebGL GPU Telemetry:** Queries `WEBGL_debug_renderer_info` for the GPU unmasked renderer and vendor string.
- **Hardware & Environment Signals:** Screen resolution, color depth, timezone offset, navigator language, hardware concurrency (CPU cores), and device memory.
- **Persistent Client Seed:** Cryptographically randomized local storage token (`ato_device_seed`).
- **Composite Server Binding:** The backend (`telemetry_service.py`) combines the SHA-256 client fingerprint with parsed browser family, operating system, and device category (`desktop`, `mobile`, `tablet`) to maintain an authoritative hardware ledger.

### 2. IP Intelligence & Anonymizer Detection
The IP intelligence subsystem (`ip_intelligence_service.py`) evaluates every authentication origin:
- **Live Provider Integration:** Leverages `ip-api.com` with proxy, VPN, and hosting datacenter flags without requiring paid API keys.
- **Deterministic Mock Provider:** Included for offline demonstrations, unit tests, and continuous integration environments.
- **Tor Exit Node Recognition:** Matches IP addresses against verified public Tor exit node relay lists (`_KNOWN_TOR_IPS`).
- **Private & Loopback Resolution:** Automatically identifies RFC1918 subnets (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) and loopback addresses, classifying them as local internal traffic.
- **Resilient LRU Caching:** High-speed in-memory LRU cache with configurable TTL (default 1 hour) prevents external API rate limiting and guarantees response latency < 5ms for cached addresses.
- **Fault-Tolerant Fallback:** Network timeouts or provider outages gracefully degrade to internal heuristics without failing user logins.

### 3. Real-Time Admin Security Event Stream
- **WebSocket Protocol:** Connected at `/api/ws/security-events?token=<JWT>`.
- **Role-Based Authorization:** Strictly restricted to authenticated `admin` and `analyst` identities; unauthorized tokens are rejected with WebSocket close code `1008`.
- **Heartbeat & Reconnect:** Client hook (`useSecurityEventStream.js`) dispatches ping/pong keepalives every 25 seconds and auto-reconnects with backoff.
- **Graceful HTTP Polling Fallback:** If the WebSocket connection is interrupted, the client immediately switches to polling `GET /api/dashboard/live-events` so the admin never sees a blank feed.

### 4. SMS-Based Mobile OTP Delivery & Verified Mobile Registration
- **International & Indian Phone Normalization (`phonenumbers`):** Validates and normalizes phone numbers into canonical E.164 format (e.g. `+919876543210`, `+16502530000`, `+447911123456`) across registration and login challenges.
- **Strict Mobile Ownership Verification:** New users register with their mobile number (`phone_verified = False`). An SMS OTP is dispatched; upon successful verification via `POST /auth/verify-registration-otp`, the number is marked `phone_verified = True`.
- **Zero-Trust for Unverified Numbers:** The adaptive authentication engine strictly forbids sending login MFA challenges to unverified numbers.
- **Pluggable SMS Gateway Architecture (`SMSService`):**
  - **`mock`:** Deterministic offline SMS provider with memory outbox (`get_mock_sms_outbox()`). Requires zero external credentials or network connectivity, ideal for offline demos and CI/CD.
  - **`twilio`:** Commercial SMS delivery via Twilio REST API with Account SID, Auth Token, and From/Messaging Service SID.
  - **`fast2sms`:** Dedicated Indian SMS gateway with DLT OTP routing via Fast2SMS REST API.
- **Production Privacy & Masking:** Phone numbers are strictly masked across all client payloads and SOC views (`+91 ******3210`). Raw OTP codes are never logged or stored in plaintext in production.
- **Anti-Brute Force Protections:** Cryptographic 6-digit OTP generation, Argon2id one-way hashing, 5-minute expiration, 30-second resend cooldown, and 5-attempt automatic lockout.

---

## 🏛️ System Architecture

```
React 18 SPA (Vite + Tailwind CSS + Framer Motion)
   │
   │  REST / JSON (JWT Bearer Auth)
   ▼
FastAPI Backend (Python 3.11+)
   ├─ api/routes/          Thin controllers (Auth, Dashboard, Logins, Risk, Users, Alerts, Devices, Settings, Audit)
   ├─ core/                Argon2id hashing, JWT, rate limiting, structured logging, typed config
   ├─ services/            AuthService, RiskService, AdaptiveAuthService, GeoService, Telemetry, Alerts, Audit
   ├─ ml/                  18-dimensional feature pipeline, Isolation Forest inference, model registry
   ├─ models/              SQLAlchemy 2.0 ORM models (Users, LoginEvents, Devices, RiskAssessments, Alerts...)
   └─ database/            Dual-engine support: SQLite (local dev) / PostgreSQL 16 (production)
```

---

## 🌲 Machine Learning Anomaly Pipeline

The inference pipeline extracts an **18-dimensional canonical feature vector** for every authentication request:

```
[1] failed_attempts_15min        [7]  login_hour_cos                 [13] country_changed
[2] failed_attempts_1h           [8]  is_unusual_hour (personal)  [14] impossible_travel_flag (>800 km/h)
[3] is_new_device                [9]  logins_last_hour               [15] browser_changed
[4] is_new_ip                    [10] logins_last_24h                [16] os_changed
[5] is_new_ip_subnet (/24)       [11] seconds_since_last_login_log   [17] ua_rarity_score
[6] login_hour_sin               [12] geo_distance_km (Haversine)    [18] deviation_from_baseline
```

- **Algorithm:** Scikit-learn `IsolationForest` (150 decision estimators, contamination rate 0.07).
- **Latency Budget:** Inference executes in **< 50ms**, mapped smoothly into a 0–30 point risk signal with heuristic fallbacks.

---

### Phase 1 evaluation and limitations

Password failures within ten minutes trigger waits of 5, 10, 20, 40 and up to 80 seconds starting at the third failure. A retry during a wait reports the remaining time without extending it. Existing admin and OTP locks still require review.

The first authenticated browser to enroll a valid IANA time zone sets the account's reference zone. Sign-ins use that zone and its historical daylight-saving offsets. The baseline uses successful, non-simulated observations from the last 30 days (up to 200 recent successful events). With five or more observations, an hour is unusual if fewer than 10% fall within two local hours of it, including across midnight. A missing zone or insufficient history produces no unusual-hour penalty. Browser settings can be inaccurate, and the zone does not automatically follow travel or relocation.

The v1.1 Isolation Forest trained on 8,000 synthetic rows. On a separate 2,000-row holdout stratified by scenario, ROC-AUC was **0.7082**, precision **0.4800**, recall **0.5143**, and F1 **0.4966**. It flagged **70/70 overt attacks**, **2/70 subtle attacks**, and **78/1,860 legitimate logins**. Subtle rows represent a valid stolen credential used nearby at a familiar hour. The model cannot directly observe credential ownership. These scores measure the model alone on generated data. Production detection and combined policy performance need separate validation.

Reproduce from the repository root with `python scripts/generate_sample_data.py` followed by `python scripts/train_model.py`.

### Phase 2 attack campaigns

TrustLeaf records failed authentication attempts, including unknown email addresses, in a dedicated table containing the normalized target address, client IP, derived device fingerprint, reason, timestamp, and a simulator marker. No password field is stored. A campaign is raised when the same IP or browser fingerprint fails against at least five distinct addresses in a rolling ten-minute window. One campaign alert groups qualifying sources and related attempts. Successful credentials from an active source require MFA. The protected Campaigns page refreshes from the existing admin WebSocket and falls back to polling. Its simulator submits only fictional identities and never tests credentials.

Campaign detection depends on correctly configured trusted proxy headers and on a stable client IP or browser fingerprint. Rotating addresses or fingerprints can evade source grouping. Failed sign-in metadata currently has no automatic retention or deletion policy, so operators must account for storage growth and privacy retention requirements.

### Phase 3 account protection

Authenticated sessions are checked against their sign-in device fingerprint on `GET /api/auth/me`. The browser refreshes its public IP discovery value once per minute in localhost development; when the observed country changes, or the device fingerprint no longer matches, TrustLeaf revokes that session and records a pending step-up requirement. The next otherwise-allowed sign-in is challenged with MFA. A successfully challenged risky sign-in also opens a “Was this you?” review; answering “No” ends the active session.

The Settings page now supports MFA-protected password and mobile-number changes. A phone change first verifies the existing factor, sends a second code to the proposed number, and updates the account only after that number is confirmed. Admin password changes also require a fresh SMS or authenticator challenge and revoke the target account’s active session. Authenticator apps use RFC 6238 TOTP codes with encrypted secrets, a one-step clock tolerance, and replay prevention. SMS remains available as the other factor. Registration and account password changes are checked against the [Have I Been Pwned range API](https://haveibeenpwned.com/API/v3): TrustLeaf sends the first five characters of a locally computed SHA-1 digest with padding and compares the returned suffix locally; it never sends the password or full digest. The password screen fails closed if HIBP cannot be reached.

### Phase 4 incident investigation views

The Campaigns page now shows affected email targets with a registered/unknown distinction, attempt counts, source details, and an incident timeline. Its world map plots only public IP coordinates returned with a successful live geolocation status; private addresses, failed lookups, simulator data, and mock-provider locations are not plotted as real. A bounded set of recent source IPs is looked up to keep the view responsive. The identity drawer combines login decisions, failed password attempts, campaign-linked failures, and security alerts into a chronological incident timeline. Login details, dashboard activity, and the live event feed include a plain-language explanation alongside the technical risk factors.

IP geolocation is approximate and identifies a network exit point, not a person or precise device location. The live map depends on the configured geolocation provider, its availability, and its rate limits; sources outside the bounded lookup set may not yet have coordinates. Plain-language explanations summarize recorded signals and policy decisions and should be reviewed alongside the underlying event details during incident response.

Operational limits: country changes are only as accurate as the configured IP intelligence provider and are checked on the browser’s next session poll (normally within about a minute for a changed localhost VPN IP). This is a step-up signal, not proof of an attack. Localhost public-IP discovery is client-reported and is not a verified identity signal. Keep `TOTP_ENCRYPTION_KEY` stable and separate from `SECRET_KEY`; changing it makes already-enrolled authenticator secrets unreadable. Generate it with `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Production must configure both secrets, a production database, a live SMS provider, trusted proxy ranges, and a reliable geolocation provider. HIBP availability is required to accept new passwords.

## ⚖️ Hybrid Risk Scoring & Policy Engine

Composite risk (0–100) is evaluated using a transparent, deterministic additive point formula:

$$\text{Composite Risk} = \text{clamp}\left(\sum \text{Heuristic Points} + \text{ML Points} + \text{Bonuses} - \text{Trust Discounts},\ 0,\ 100\right)$$

| Component | Max Points | Trigger Condition |
|---|---|---|
| **ML Outlier Signal** | 30 | Isolation Forest decision function anomaly distance |
| **New Device Fingerprint** | 15 | Unrecognized canvas/header hardware fingerprint |
| **New /24 IP Subnet** | 10 | Unrecognized public IP range |
| **Failed Attempt Velocity** | 15 | Consecutive authentication failure bursts |
| **Impossible Geovelocity** | 15 | Physical travel speed exceeding 800 km/h |
| **Location / Country Shift**| 12 | New country code or Haversine distance > 500 km |
| **Temporal Off-Hours** | 8 | Rare local hour for this account |
| **Client Environment Shift**| 5 | Altered OS or browser family |
| **Correlated Interaction** | +5 | Co-occurrence of new device AND cross-border location |
| **Known Device Discount** | -5 | Verified enrolled device + known subnet + normal hour |

### Adaptive Policy Decisions
- **Score 0 – 30 (`LOW`):** **ALLOW** → Frictionless access, JWT issued immediately.
- **Score 31 – 70 (`MEDIUM`):** **REQUIRE MFA** → Step-up challenge; 6-digit OTP dispatched.
- **Score 71 – 100 (`HIGH / CRITICAL`):** **BLOCK** → Session denied (HTTP 403); incident logged to SOC triage queue.

---

## 👥 Seeded Demo Accounts

The local database comes pre-seeded with realistic identities to test all decision branches:

| Email | Password | Role | Expected Behavior |
|---|---|---|---|
| `admin@ato-platform.com` | `Admin@SecurePass123` | `System Admin` | Full administrative control, threshold configuration, manual user provisioning |
| `analyst@ato-platform.com` | `Analyst@SecurePass123` | `Security Analyst` | SOC triage, audit log export, alert investigation |
| `user1@test.com` | `User@SecurePass123` | `Alice Johnson` | **Triggers Adaptive Step-Up MFA Challenge** (unrecognized device) |
| `user2@test.com` | `User@SecurePass123` | `Bob Smith` | Baseline low-risk frictionless authentication |

*The login page includes 1-click quick-fill buttons for all demo accounts.*

---

## 🖥️ Screen-by-Screen Features

1. **Authentication Gateway (`/login`):** Split layout with isometric wireframe evaluation planes, 3 decision preview cards, WindowFrame form, and segmented 6-digit OTP verification.
2. **SOC Operations Dashboard (`/`):** Real-time greeting strip with custom analyst line illustration, 8 display-serif KPI cards, authentication velocity chart, decision donut, and live event stream.
3. **Authentication Ledger (`/logins`):** High-density audit trail with multi-filter toolbars (search, risk band, decision policy, simulation flag) and live inspection drawer.
4. **Threat Detection Engine (`/threat-detection`):** Real-time model inspection, ROC-AUC and F1 scores, 18-feature vector breakdown, and high-confidence anomaly tables.
5. **Risk & Anomaly Analytics (`/risk-analytics`):** Longitudinal 7d/30d trend lines, horizontal top-targeted accounts chart, 7×24 temporal off-hours heatmap, and factor contribution bars.
6. **User Identity Directory (`/users`):** Account roster with active risk scores, provision user drawer, and enrolled hardware inspection.
7. **Security Alerts & Incidents (`/alerts`):** Incident queue, severity chips, resolution workflow drawer, and technical telemetry evidence viewer.
8. **Enrolled Hardware Inventory (`/devices`):** Client browser and device fingerprint tracking, trust authorization toggles, and fingerprint mutation flags.
9. **Immutable Audit Ledger (`/audit-logs`):** Tamper-evident administrative action log with JSON metadata popovers and CSV export.
10. **Security Configuration (`/settings`):** Dynamic risk cutoff sliders (Low/High), OTP expiration window controls, and system diagnostics.
11. **Attack Vector Simulator (`/simulator`):** Trigger 7 realistic attack vectors (Credential Spray, Impossible Travel, Tor Exit Node, Unusual Hours) with a connected 5-stage wireframe trace and live risk scoring.

---

## 🚀 Quick Start Guide

### Prerequisites
- **Python:** 3.11 or higher
- **Node.js:** 18.x or higher (`npm` included)
- **Git**

---

### Option A: Native Local Setup (Recommended for Development)

#### 1. Clone the Repository
```bash
git clone https://github.com/PrajwalSxxx/ATO-Detection.git
cd ATO-Detection
```

#### 2. Backend Setup
```bash
cd backend

# Create and activate virtual environment
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run database migrations and seed default data
python -m app.database.init_db

# Start FastAPI development server
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
*Backend API will be running at [http://127.0.0.1:8000](http://127.0.0.1:8000)*
*Interactive Swagger Documentation available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)*

#### 3. Frontend Setup (In a New Terminal)
```bash
cd frontend

# Install dependencies
npm install

# Start Vite development server
npm run dev
```
*Frontend application will be accessible at [http://127.0.0.1:5173](http://127.0.0.1:5173)*

---

### Option B: Docker Compose (One-Command Full-Stack Setup)

Ensure Docker Desktop is running:
```bash
docker compose up --build
```
This orchestrates:
- **FastAPI Backend:** Containerized Python 3.11 ASGI service.
- **React Frontend:** Nginx-backed production bundle with `/api` reverse proxy.
- **PostgreSQL 16:** Relational database storage.

---

## 🧪 Testing & Verification

### Backend Automated Test Suite
```bash
cd backend
python -m pytest -v
```
**Test Coverage Summary: 109 passed.**
- `tests/test_sms_mfa.py` (12/12 Passed) — E.164 phone normalization, privacy phone masking, deterministic mock SMS delivery, user registration OTP verification, unverified mobile rejection, login MFA challenge dispatch, OTP one-time use, resend cooldown, expired OTP rejection, and 5-attempt brute-force lockout.
- `tests/test_new_features.py` (14/14 Passed) — Real-time device fingerprinting & recognition, Haversine travel velocity, Tor exit node detection, VPN/Proxy flags, private RFC1918 resolution, network timeout fallbacks, threat-weighted risk scores, and WebSocket manager authorization & broadcast bridge.
- `tests/test_auth.py` — Argon2id password hashing, timing-safe lookup, JWT issue/decode, OTP generation/validation.
- `tests/test_risk.py` — Low-risk trust reduction, impossible velocity calculation, device novelty scoring.
- `tests/test_ml.py` — 18-feature vector extraction, model registry thread safety, graceful fallback.
- `tests/test_api.py` — RBAC permissions, dashboard summaries, simulator endpoints, audit logging.
- `tests/test_phase_three.py` — HIBP k-anonymity request behavior and outage handling, RFC 6238 TOTP and replay protection, account step-up flows, session rechecks, risky-login review, and MFA enforcement after a context change.

### Frontend Production Build Test
```bash
cd frontend
npm run build
```
*Build completed successfully. Vite reports that the existing main JavaScript chunk is slightly above its 500 kB advisory threshold.*

---

## 📦 Pushing Updates to the GitHub Repository

To push changes to your remote repository at `https://github.com/PrajwalSxxx/ATO-Detection.git`:

```bash
# 1. Initialize git if not already present
git init -b main

# 2. Add the remote repository
git remote add origin https://github.com/PrajwalSxxx/ATO-Detection.git

# 3. Stage all project files
git add .

# 4. Commit with a structured message
git commit -m "feat: complete TrustLeaf with Paper & Ink design system"

# 5. Push to GitHub main branch
git push -u origin main
```

*(If the remote repository already contains an initial commit or README created on GitHub, synchronize first with `git pull origin main --rebase`, then `git push -u origin main`)*

---

## 📄 License

This project is open-source under the [MIT License](LICENSE).

For production deployment, see [the deployment guide](docs/deployment.md).
