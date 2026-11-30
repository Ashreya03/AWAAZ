# AWAAZ — From Voice to Verified Action

AWAAZ is a voice-first civic-operations hackathon MVP. A resident speaks about a problem, reviews the filled report, submits it, and later confirms or disputes the fix. Staff work the same queue in the same app shell. The runnable stack is in `awaaz/`; the root `docker-compose.yml` builds it. Root machine-learning challenge scripts and data are unchanged.

This README states what is real, what is simulated, and what is not supported. All offices, officers, wards, schemes and records named in the demo are fictional and labelled "Demo data". No government system is connected and no accuracy claim is made.

## Run locally with Docker

Requirements: Docker Engine and Docker Compose v2. No `.env` file, no keys and no manual setup are needed.

```sh
docker compose up --build
```

Open <http://localhost:8080>. The API is at `/api/v1`, the health endpoint is `/api/v1/health`, and the docs are at `/docs`. The same Compose file is available from `awaaz/` with `cd awaaz && docker compose up --build`.

Compose starts PostgreSQL, applies Alembic migrations, seeds fictional demo data, waits for health checks, and serves the React app through Nginx on host port 8080. Database and uploaded images use separate named volumes. `docker compose down` keeps them; `docker compose down -v` deletes them. `.env.example` documents every variable if you want to override a default.

## Demo accounts

All demo accounts use the password `Awaaz-demo-2026`. The login page has a collapsed "Demo accounts" panel when demo mode is on. Public sign-up creates citizens only.

| Username | Role | Department |
|---|---|---|
| `demo-citizen` | Resident | — |
| `demo-field-water` | Field officer | Water Services |
| `demo-supervisor-water` | Department supervisor | Water Services |
| `demo-field-roads` | Field officer | Roads & Transport |
| `demo-supervisor-roads` | Department supervisor | Roads & Transport |
| `demo-field-sanitation` | Field officer | Sanitation |
| `demo-supervisor-sanitation` | Department supervisor | Sanitation |
| `demo-field-drainage` | Field officer | Drainage & Sewage |
| `demo-supervisor-drainage` | Department supervisor | Drainage & Sewage |
| `demo-field-lighting` | Field officer | Public Lighting |
| `demo-supervisor-lighting` | Department supervisor | Public Lighting |
| `demo-district-admin` | District administrator | District-wide |

Set `AWAAZ_DEMO_SEED=false` to omit the sample accounts and records. Do not expose a demo-seeded instance to the public internet.

## What is real

- Persistent FastAPI and PostgreSQL stack with Alembic migrations, Argon2 password hashing, short-lived bearer tokens, and browser-route protection backed by server-enforced roles.
- Four enforced roles. Citizens see only their own cases, field officers only their assignments, supervisors only their department, and district administrators the district-wide queue. Cross-citizen access returns not found.
- Report lifecycle: sign-in, EN/HI/TE preference, separate original transcript and editable description, category and subcategory, urgency and safety flags, affected count, manual address and jurisdiction fields, optional browser location, up to five private images, review and idempotent submission, a human-readable `AWZ-YYYY-NNNNNN` reference only after commit, status history, escalation, evidence additions, and resident confirmation or dispute.
- Field and department work: assignment, acknowledgement, inspection notes and photos, work plan, supervisor approval or return, progress, resource request, delay reason, completion evidence, and resident verification. District administration can close a case only after resident verification.
- Private uploads: allowed extension, content type, size and file signature checks; random storage keys; every download repeats the complaint's role and ownership check. Docker stores images on a private volume; serverless stores them in Postgres (`AWAAZ_UPLOAD_BACKEND=db`, 2 MB per image).
- Low-connectivity support: the browser outbox queues unsent reports and images in IndexedDB, retries on reconnect or user action, and separates local drafts from server-confirmed references. Browser storage is device-local and not encrypted.
- District operations: cross-department queue, overdue and open totals, workload summaries, routing corrections, escalation records, actual-data CSV export, and operator-managed local categories and responsibility rules. Seeded rules are sample-config data, not universal civic responsibilities.

## What is simulated

- **Parsing.** By default a rule-based keyword parser suggests category, subcategory, urgency, safety flag, affected count and landmark from EN/HI/TE keywords. It returns no fake probability and never replaces the resident's original text. If `OPENROUTER_API_KEY` is set on the backend, an OpenRouter call can assist; on error or timeout it falls back to rules. The key is never exposed to the browser. Local Docker runs without a key and shows "Rule-based parser"; the live Vercel deployment has a key and shows "AI-assisted". English, Hindi and Telugu are the only implemented interface locales.
- **Voice input.** Wispr Flow is system dictation installed on the user's machine. It types into the focused text box; AWAAZ makes no Wispr API call. A large mic button uses the browser `SpeechRecognition` API where available, which may use a browser vendor service and varies by browser, and shows a clear message when unsupported. Speech synthesis reads short text back where available. Keyboard entry always works.
- **Locations and offices.** "Use my location" asks permission, then resolves coordinates and snaps them to the nearest fictional demo ward. Beyond 25 km the UI labels the result as demo routing to the nearest simulated ward. Offices and fictional officials have no real phone numbers. The citizen "Past records" panel and the review card use the same two informational entries only: CPGRAMS and Swachh Bharat Mission-Urban, each labelled "Related schemes (informational). Informational only, no eligibility advice."
- **Routing.** A complaint can stay in human review when the local rule is unconfigured or low-confidence. Staff-confirmed routing is audited and visible. AWAAZ does not transmit the report to any authority.

## What is not supported

No government integration, real officials, real phone numbers, verified authority responses or accuracy claims. No backend speech-to-text provider, audio upload, map or geocoder beyond an optional Nominatim proxy, duplicate detection, automated verification, external identity, SMS, email or WhatsApp, scheme eligibility decisions, or real-time contractor and resource allocation. No claim is made about languages other than EN/HI/TE.

## Report walkthrough

1. Sign in as `demo-citizen` (Telugu preferred). Speak or dictate a complaint, check the review card, add an optional photo, and submit. Set the location with "Use my location" or a demo ward chip.
2. Sign in as `demo-supervisor-water`; assign the report to `demo-field-water` with a reason.
3. Sign in as `demo-field-water`; acknowledge, inspect, add evidence, create a work plan, get supervisor approval, record progress, then completion evidence.
4. Return to `demo-citizen`; confirm or dispute the fix with a reason. District administration closes only after resident verification.

## Vercel and Supabase deployment

Scaffolding is in `vercel.json`, `api/index.py`, root `requirements.txt`, and `scripts/init_remote_db.sh`. Deployment is manual and requires credentials; no keys are committed. The Vercel project serves the Vite build as static files and the FastAPI app as a Python function. Git auto-deploy is not connected, so after code changes run `vercel --prod` from a machine with Vercel access. Current live URL: https://awaaz-six-beta.vercel.app.

1. Create a Supabase project. Use the **transaction pooler** connection string (port 6543, `sslmode=require`) as `DATABASE_URL`.
2. Initialise the remote database once from a local machine. This applies migrations and seeds fictional demo data; it does not run at cold start.

   ```sh
   DATABASE_URL='postgresql+psycopg://user:password@host:6543/postgres?sslmode=require' ./scripts/init_remote_db.sh
   ```

3. Set Vercel variables. Use a random secret of at least 32 characters; leave the key unset to keep rule-based parsing.

   ```sh
   vercel env add DATABASE_URL
   vercel env add AWAAZ_SECRET_KEY
   vercel env add AWAAZ_DEMO_SEED true
   vercel env add AWAAZ_UPLOAD_BACKEND db
   vercel env add OPENROUTER_API_KEY   # optional
   vercel --prod
   ```

4. Smoke-test `<LIVE_URL>` end to end. Check `/api/v1/health`, sign up, speak, auto-fill, submit, take staff action, and verify as the resident. Confirm that FastAPI sees the original path after the Vercel rewrite. Replace `<LIVE_URL>` above with the verified URL.

The Vite app builds to `awaaz/frontend/dist`. `/api/(.*)` and `/docs` rewrite to `/api/index`, which carries the original path in `__awaaz_path`; `api/index.py` restores it before FastAPI routes the request. Serverless has no writable persistent disk, so use `AWAAZ_UPLOAD_BACKEND=db`. If pooled connections exhaust on Supabase, switch the engine in `awaaz/backend/app/core/database.py` to `NullPool`.

## Checks

Backend, from `awaaz/backend/`:

```sh
python -m pip install -r requirements.txt
pytest -q
```

Frontend, from `awaaz/frontend/`:

```sh
npm install
npm test
npm run build
```

## Deployment and data cautions

This is a hackathon MVP, not a public-service production deployment. Before accepting real resident data, deploy behind TLS, replace all demo secrets and credentials, disable demo seeding, establish verified local routing and contact data, add account provisioning and recovery, retention and deletion policies, backups and restore drills, monitoring and incident response, and an independent privacy and security review. The browser outbox is not encrypted, server evidence storage has no malware scanning or image re-encoding, and notifications are in-app only. Login throttling is process-local and is not a distributed rate limiter.
