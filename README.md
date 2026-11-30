<p align="center">
  <img src="docs/assets/awaaz-logo.svg" alt="AWAAZ logo" width="120" height="120">
</p>

<h1 align="center">AWAAZ</h1>

<p align="center"><strong>From Voice to Verified Action</strong></p>

<p align="center">
  <a href="https://awaaz-six-beta.vercel.app"><strong>Live Demo →</strong></a>
  ·
  <a href="#run-locally-with-docker"><strong>Run Locally →</strong></a>
  ·
  <a href="#architecture"><strong>Architecture →</strong></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/status-hackathon%20MVP-orange" alt="Status">
  <img src="https://img.shields.io/badge/stack-FastAPI%20%7C%20React%20%7C%20PostgreSQL-blue" alt="Stack">
  <img src="https://img.shields.io/badge/voice-first%20design-brightgreen" alt="Voice-first">
  <img src="https://img.shields.io/badge/multilingual-EN%20%7C%20HI%20%7C%20TE-9cf" alt="Multilingual">
</p>

---

**AWAAZ** is a voice-first civic-operations hackathon MVP. A resident speaks about a problem, reviews the filled report, submits it, and later confirms or disputes the fix. Staff work the same queue in the same app shell.

> **What this is:** A working, deployable prototype for a civic complaint workflow — voice input, rule-based / AI-assisted parsing, location autofill, role-aware queues, idempotent submission, and resident-verified closure.
>
> **What this is not:** A government integration. No real officials, real phone numbers, verified authority responses, or accuracy claims. All offices, officers, wards, schemes, and records in the demo are **fictional** and labelled **Demo data**. No government system is connected.

---

## Workflow

```mermaid
flowchart TD
    subgraph Citizen["Citizen (Resident)"]
        C1["Sign in / Sign up\n(EN / HI / TE)"]
        C2["Speak screen\n• Large dictation box\n• Browser SpeechRecognition\n• Wispr Flow system dictation"]
        C3["Auto-parse review card\n• Category / subcategory\n• Urgency & safety flag\n• Landmark & affected count\n• Fictional responsible office"]
        C4["Edit any field\n• Original transcript preserved\n• Never overwrites user edits"]
        C5["Use my location\nor demo ward chip\n→ ward / jurisdiction / office"]
        C6["Submit (idempotent)\n→ AWZ-YYYY-NNNNNN ref"]
    end

    subgraph Staff["Staff (same app shell)"]
        S1["Supervisor sees queue\nassigns field officer"]
        S2["Field officer\nacknowledges → inspects\n→ creates work plan"]
        S3["Supervisor approves\nor forwards plan"]
        S4["Field officer progresses\n→ completion photo\n→ submits for verification"]
    end

    subgraph Verification["Resident Verification"]
        V1["Citizen notified\n→ Past records panel"]
        V2["Confirms fix\nor disputes with reason"]
        V3["District admin\ncloses only after\nresident verification"]
    end

    C1 --> C2
    C2 -->|"~700ms debounce"| C3
    C3 --> C4
    C4 --> C5
    C5 --> C6
    C6 --> S1
    S1 --> S2
    S2 --> S3
    S3 --> S4
    S4 --> V1
    V1 --> V2
    V2 -->|"confirmed"| V3
    V2 -->|"disputed"| S2

    classDef citizen fill:#0f766e,color:#fff,stroke:#0d9488,stroke-width:2px;
    classDef staff fill:#1e3a8a,color:#fff,stroke:#3b82f6,stroke-width:2px;
    classDef verify fill:#7c2d12,color:#fff,stroke:#ea580c,stroke-width:2px;

    class C1,C2,C3,C4,C5,C6 citizen;
    class S1,S2,S3,S4 staff;
    class V1,V2,V3 verify;
```

**The loop in 30 seconds, zero typing required:**
1. **Speak** — Hold your Wispr Flow key or tap the mic button. Your words appear in the box.
2. **Glance** — The review card auto-fills category, subcategory, urgency, landmark, affected count, and the responsible fictional office.
3. **Submit** — Tap once. You get a human-readable `AWZ-YYYY-NNNNNN` reference.

---

## Screenshots

| Sign-in (demo accounts panel) | Speak screen with auto-filled review card |
|:---:|:---:|
| ![Sign-in](docs/screenshots/01-login.png) | ![Speak screen](https://github.com/user-attachments/assets/257547b9-791e-47e5-8b80-f0de3ef34d69) |

| My reports (citizen) | Staff queue (supervisor) |
|:---:|:---:|
| ![My reports](https://github.com/user-attachments/assets/c3fa8168-8094-4aba-8a75-591a19d735bd)) | ![Staff queue](https://github.com/user-attachments/assets/6119faa4-da95-42da-926b-63dbcd783bda) |

---

## What is Real

- **Persistent stack** — FastAPI + PostgreSQL with Alembic migrations, Argon2 password hashing, short-lived bearer tokens, server-enforced roles.
- **Four roles, zero cross-access** — Citizens see only their cases; field officers only their assignments; supervisors only their department; district admins see the district-wide queue. Cross-citizen access returns 404.
- **Complete report lifecycle** — Sign-in, EN/HI/TE preference, original transcript + editable description, category/subcategory, urgency & safety flags, affected count, optional browser location, up to 5 private images, review + idempotent submission, `AWZ-YYYY-NNNNNN` reference only after commit, status history, escalation, evidence, resident confirm/dispute.
- **Field & department work** — Assignment, acknowledgement, inspection notes & photos, work plan, supervisor approval/return, progress, resource request, delay reason, completion evidence, resident verification. District admin closes only after resident verification.
- **Private uploads** — Extension, content-type, size, and file-signature checks; random storage keys; every download repeats the complaint's role/ownership check. Docker: private volume. Serverless: Postgres (`AWAAZ_UPLOAD_BACKEND=db`, 2 MB/image).
- **Low-connectivity support** — Browser outbox queues unsent reports & images in IndexedDB, retries on reconnect or user action, separates local drafts from server-confirmed references. Device-local, not encrypted.
- **District operations** — Cross-department queue, overdue/open totals, workload summaries, routing corrections, escalation records, actual-data CSV export, operator-managed local categories & responsibility rules.

---

## What is Simulated

| Area | Behaviour |
|------|-----------|
| **Parsing** | Default: rule-based keyword parser (EN/HI/TE) — no fake probability, never replaces original text. Optional: OpenRouter call when `OPENROUTER_API_KEY` is set (live Vercel); falls back to rules on error/timeout. Key never exposed to browser. |
| **Voice input** | Wispr Flow = system dictation on your machine (types into the focused box). No Wispr API call. Mic button uses browser `SpeechRecognition` (varies by browser/vendor). Speech synthesis reads back short text. Keyboard always works. |
| **Locations & offices** | "Use my location" asks permission, resolves via Nominatim, snaps to nearest **fictional** demo ward. Beyond 25 km → labelled "Demo routing: nearest simulated ward". Demo ward chips work on plain HTTP. Offices/officials are fictional, no real phone numbers. |
| **Schemes** | Citizen "Past records" panel and review card show exactly two informational entries: **CPGRAMS** and **Swachh Bharat Mission-Urban**, each labelled *"Related schemes (informational). Informational only, no eligibility advice."* |
| **Routing** | Unconfigured/low-confidence → human review. Staff-confirmed routing is audited and visible. **No transmission to any authority.** |

---

## What Is Not Supported

No government integration, real officials, real phone numbers, verified authority responses, or accuracy claims. No backend speech-to-text provider, audio upload, map/geocoder beyond optional Nominatim proxy, duplicate detection, automated verification, external identity, SMS/email/WhatsApp, scheme eligibility decisions, or real-time contractor/resource allocation. No claim for languages other than EN/HI/TE.

---

## Report Walkthrough

1. **Sign in** as `demo-citizen` (Telugu preferred). Speak or dictate a complaint, check the review card, add an optional photo, submit. Set location with "Use my location" or a demo ward chip.
2. **Sign in** as `demo-supervisor-water`; assign to `demo-field-water` with a reason.
3. **Sign in** as `demo-field-water`; acknowledge, inspect, add evidence, create work plan, get supervisor approval, record progress, submit completion evidence.
4. **Return** to `demo-citizen`; confirm or dispute the fix with a reason. District admin closes only after resident verification.

---

## Run Locally with Docker

**Requirements:** Docker Engine and Docker Compose v2. No `.env` file, no keys, no manual setup.

```sh
docker compose up --build
```

Open <http://localhost:8080>. The API is at `/api/v1`, health at `/api/v1/health`, docs at `/docs`. Equivalent Compose file at `awaaz/docker-compose.yml`.

Compose starts PostgreSQL, runs Alembic migrations, seeds fictional demo data, waits for health checks, serves the React app via Nginx on host port **8080**. Database and uploads use named volumes. `docker compose down` preserves them; `docker compose down -v` deletes them.

`.env.example` documents every variable if you want to override a default.

---

## Demo Accounts

All demo accounts use password `Awaaz-demo-2026`. The login page has a **collapsed "Demo accounts" panel** when demo mode is on. Public sign-up creates citizens only.

| Username | Role | Department |
|----------|------|------------|
| `demo-citizen` | Resident | — |
| `demo-field-water` | Field officer | Water Services |
| `demo-supervisor-water` | Supervisor | Water Services |
| `demo-field-roads` | Field officer | Roads & Transport |
| `demo-supervisor-roads` | Supervisor | Roads & Transport |
| `demo-field-sanitation` | Field officer | Sanitation |
| `demo-supervisor-sanitation` | Supervisor | Sanitation |
| `demo-field-drainage` | Field officer | Drainage & Sewage |
| `demo-supervisor-drainage` | Supervisor | Drainage & Sewage |
| `demo-field-lighting` | Field officer | Public Lighting |
| `demo-supervisor-lighting` | Supervisor | Public Lighting |
| `demo-district-admin` | District admin | District-wide |

Set `AWAAZ_DEMO_SEED=false` to omit sample accounts/records. Do not expose a demo-seeded instance to the public internet.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Client (Browser)                         │
│  React 19 + Vite + Tailwind 4                                   │
│  • SpeakScreen (voice-first)                                    │
│  • ReviewCard (auto-parse + edit)                               │
│  • LocationButton (geo + demo wards)                            │
│  • IndexedDB outbox (offline)                                   │
└──────────────────────────┬──────────────────────────────────────┘
                           │ HTTPS / localhost:8080
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                      Nginx (static + proxy)                     │
│  • SPA fallback → index.html                                    │
│  • /api/* → FastAPI                                             │
│  • CSP, security headers                                        │
└──────────────────────────┬──────────────────────────────────────┘
                           │
           ┌───────────────┴───────────────┐
           ▼                               ▼
    ┌─────────────────┐             ┌─────────────────┐
    │   FastAPI       │             │  PostgreSQL 16  │
    │   (Python 3.12) │             │  (Alembic)      │
    │                 │             │                 │
    │ • /auth/*       │             │ • Users, roles  │
    │ • /complaints/* │             │ • Complaints    │
    │ • /reports/parse│             │ • Evidence      │
    │ • /geo/resolve  │             │ • Offices,      │
    │ • /offices/lookup│            │   schemes       │
    │ • /config/public│             │ • StoredImage   │
    └─────────────────┘             └─────────────────┘
```

**Key modules (backend):**

| Module | Purpose |
|--------|---------|
| `app/services/parser_rules.py` | Multilingual keyword parser (EN/HI/TE + romanised), zero deps |
| `app/services/parser_llm.py` | Optional OpenRouter call, strict JSON schema, 6s timeout |
| `app/services/geo.py` | Haversine + Nominatim reverse geocode (1 req/s), demo ward snap |
| `app/services/offices.py` | Fictional office + officials + 2 informational schemes |
| `app/api/voice.py` | `/config/public`, `/reports/parse`, `/geo/resolve`, `/offices/lookup` |

---

## Vercel + Supabase Deployment

The Vercel project serves the Vite build as static files and the FastAPI app as a Python function. Git auto-deploy is not connected — run `vercel --prod` after code changes.

**Live URL:** https://awaaz-six-beta.vercel.app

### One-time setup

1. **Supabase** — Create a project. Use the **transaction pooler** connection string (port 6543, `sslmode=require`) as `DATABASE_URL`.

2. **Initialise remote DB** (run once from your machine, not at cold start):
   ```sh
   DATABASE_URL='postgresql+psycopg://user:password@host:6543/postgres?sslmode=require' ./scripts/init_remote_db.sh
   ```

3. **Vercel environment variables** (Production + Preview):

   | Variable | Value | Notes |
   |----------|-------|-------|
   | `DATABASE_URL` | Supabase pooler URL | Required |
   | `AWAAZ_SECRET_KEY` | Random ≥ 32 chars | Required |
   | `AWAAZ_DEMO_SEED` | `true` | Seeds demo data |
   | `AWAAZ_DEMO_MODE` | `true` | Shows demo panel |
   | `AWAAZ_UPLOAD_BACKEND` | `db` | Serverless = Postgres |
   | `OPENROUTER_API_KEY` | *your key* | Optional; AI parser badge |

4. **Deploy:**
   ```sh
   vercel --prod
   ```

5. **Verify:** `curl <URL>/api/v1/health` → `{"status":"ok","database":"connected"}`. End-to-end smoke test: sign up, speak, auto-fill, submit, staff action, resident verify.

**Notes:** The Vite app builds to `awaaz/frontend/dist`. `/api/(.*)` and `/docs` rewrite to `/api/index` (`__awaaz_path` carries the original path). Serverless has no persistent disk → `AWAAZ_UPLOAD_BACKEND=db` (2 MB/image). If pooled connections exhaust, switch `database.py` engine to `NullPool`.

---

## Checks

**Backend** (from `awaaz/backend/`):
```sh
python -m pip install -r requirements.txt
pytest -q
```

**Frontend** (from `awaaz/frontend/`):
```sh
npm install
npm test
npm run build
```

All tests pass (27 backend, 6 frontend). `git grep` for secrets returns only placeholders.

---

## Deployment & Data Cautions

This is a **hackathon MVP**, not a production deployment. Before accepting real resident data:

- Deploy behind TLS, rotate all secrets, disable demo seeding
- Establish verified local routing/contact data, account provisioning/recovery
- Retention/deletion policies, backups & restore drills
- Monitoring, incident response, independent privacy/security review
- Browser outbox is not encrypted; server evidence storage has no malware scanning or image re-encoding
- Notifications are in-app only; login throttling is process-local, not distributed

---

## License & Attribution

Hackathon prototype. The Devanagari "आ" brand mark is rendered via system fonts. All demo data is fictional. No government affiliation implied.

---

<p align="center">
  Built for the Civic Services hackathon · <a href="https://awaaz-six-beta.vercel.app">awaaz-six-beta.vercel.app</a>
</p>
