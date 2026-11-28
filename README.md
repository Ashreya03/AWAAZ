# AWAAZ — From Voice to Verified Action

AWAAZ is a multilingual, voice-first civic-operations hackathon MVP. It connects resident reports to locally configured responsibility rules, field work, supervisor review and resident-verified outcomes. The app is designed for mobile use, limited typing and low-connectivity sessions. It does **not** connect to government systems or certify an authority's response.

The existing machine-learning challenge scripts and data at the repository root are unchanged. The runnable AWAAZ stack is in `awaaz/`; root `docker-compose.yml` builds that stack.

## Run from a clean clone

Requirements: Docker Engine and Docker Compose v2.

1. Copy `.env.example` to `.env`. Set `AWAAZ_SECRET_KEY` to a random value of at least 32 characters and set `AWAAZ_DB_PASSWORD` to a URL-safe password (letters, numbers and hyphens).
2. Run:

   ```sh
   docker compose up --build
   ```

3. Open [http://localhost:8080](http://localhost:8080). The default bind is loopback-only.

The same Compose file is available within `awaaz/` for teams that start there:

```sh
cd awaaz
# Copy .env.example to .env and set the two secrets as above.
docker compose up --build
```

Compose starts PostgreSQL, runs Alembic migrations and (when enabled) fictional seed data before serving the API, waits for health checks, and serves the React app through Nginx. The PostgreSQL database and private uploads have separate named volumes. `docker compose down` preserves both; `docker compose down -v` **deletes** them.

## Fictional demo accounts

All demo accounts use `Awaaz-demo-2026`. The login page has a role shortcut for the primary accounts. These names, districts, assignments and records are fictional and visibly marked as simulated.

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

Use the shortcuts or log in as each staff role to inspect the separate queues. Set `AWAAZ_DEMO_SEED=false` to omit the sample records/accounts; public registration creates citizen accounts only. Do not expose demo credentials or a demo-seeded instance to the public internet.

## Telugu water-pipeline walkthrough

1. Sign in as `demo-citizen` (preferred language: Telugu). Create a report with a short Telugu title and transcript, select **Water supply → Pipeline leak**, add a landmark in **Ward 4, Example District**, review the details and explicitly submit. A human-readable `AWZ-YYYY-NNNNNN` reference appears only after the backend commits the report. The fictional Ward 4 rule is a seed configuration, not a universal municipal mapping.
2. Sign in as `demo-supervisor-water`; assign the report to `demo-field-water` and enter an assignment reason.
3. Sign in as `demo-field-water`; acknowledge, record inspection findings and optional inspection photos, create a work plan, then have the supervisor approve it before recording progress. Add a completion photo and describe the work before submitting it for resident verification.
4. Return to `demo-citizen`. Review the timeline/evidence and either confirm the fix or dispute it with a reason. Only the resident can record that decision. District administration can close a case only after resident verification.

An unconfigured or low-confidence location/category rule stays in **human review**. A district administrator can confirm the department with a reason. Staff-confirmed routing is audited and visible; AWAAZ does not transmit the report to that authority.

## What works in this MVP

- **Four server-enforced roles:** citizens see only their own cases, field officers only their assignments, supervisors only their department and district administrators can review the district-wide queue. Cross-citizen access returns not-found; browser route protection is not the security boundary.
- **Citizen report lifecycle:** registration/sign-in, persisted EN/HI/TE preference, original report and editable transcript preserved separately, category/subcategory, urgency, safety flags, affected count, manual address/jurisdiction fields, opt-in browser location, up to five private images, review/confirmation, idempotent submission, reference, status history, escalation request, evidence additions, and resident confirmation/dispute.
- **Field and department work:** assignment/acknowledgement, inspection record, image evidence, work plan, supervisor approval/forwarding/return, progress, resource request, delay reason/next action, completion evidence and resident verification.
- **District operations:** cross-department queue, overdue/open totals, workload and status summaries, routing correction, escalation records and actual-data CSV export.
- **Extensible routing/catalog:** seeded roads/transport, water, sanitation/waste, drainage/sewage, electricity/public lighting, public spaces and environment categories. District administrators can add localized categories, jurisdictions, departments and category/subcategory/locality responsibility rules. Rule mappings are not hardcoded as universal civic responsibilities; only fictional sample-district rules are seeded.
- **Private uploads and records:** files are constrained by extension, content type, size and basic file signature; random storage keys are private and each download repeats the complaint's role/ownership check. Uploads and activity/audit records are persisted.
- **Low-connectivity support:** the form can queue unsent reports and selected images in browser IndexedDB, retries on reconnect or by user action, displays upload progress and distinguishes local drafts from server-confirmed references. Local drafts are cleared when the user signs out; users can also delete a specific draft. Browser storage is not encrypted and is device-local.

## Language, voice and verification boundaries

The interface strings and seeded category labels are sourced from `awaaz/frontend/src/locales/{en,hi,te}.json`; a test checks that the catalogs stay in sync. The UI can use browser speech recognition when the browser exposes it for the selected language. It may rely on that browser/vendor's service and support varies. The transcript remains editable and is never treated as verified; manual text entry always works. Browser speech synthesis reads short instructions where available. English/Hindi/Telugu are the only implemented/tested interface locales; the catalog is not a claim that other scheduled Indian languages, translation or speech recognition are supported.

An explicit keyword heuristic can suggest a complaint category and shows its keyword-match count. It is not AI, a probability, a verified classification or an accuracy claim; it never replaces the resident's original text. The optional backend STT provider contract is a seam only: no backend speech provider is configured, and this demo does not upload audio. Location coordinates are requested only after the user action; no GPS is guessed. No map/geocoder, duplicate detector, automated verification, external identity, SMS/email/WhatsApp, government integration, scheme eligibility decision or real-time contractor/resource allocation is implemented. Schemes are only listed when an authorized operator has entered a source record; the MVP ships with no verified scheme directory.

## Development and checks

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

`docker-compose.yml` at the repository root and `awaaz/docker-compose.yml` are equivalent Compose entry points. The FastAPI API is versioned under `/api/v1`; the OpenAPI docs are available at `/docs`.

## Deployment and data cautions

This is a hackathon MVP, not a public-service production deployment. Before accepting real resident data, deploy behind TLS, replace all demo secrets/credentials, disable demo seeding, establish verified local routing/contact data, account provisioning and recovery, retention/deletion and consent policies, database/upload backups and restore drills, monitoring and incident response, and an independent privacy/security review. The browser outbox is not encrypted; server evidence storage has no malware scanning or image re-encoding. Notification delivery is in-app only. Authentication uses short-lived bearer tokens and Argon2 password hashes; login throttling is process-local and is not a distributed production rate limiter.
