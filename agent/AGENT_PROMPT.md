# AWAAZ Round 2: Agent Build Brief

You are an autonomous senior full-stack engineer. Take the existing AWAAZ repo from "works but not voice-first, not deployed" to "judge-ready and live" **today**. The hard deadline is tonight, 30 Nov, 11:59 pm. Work in the milestone order below, commit and push after each milestone, and do not stop to ask questions. If something is ambiguous, pick the simplest option, keep going, and list it under "Assumptions" in your final report. Spend at most 45 minutes stuck on any single problem, then use the fallback in `ARCHITECTURE.md`.

Read first (15 minutes max): `README.md`, `docker-compose.yml`, `awaaz/backend/app/{main.py,seed.py,schemas.py,models/entities.py,core/config.py,api/routes.py}`, `awaaz/frontend/src/{App.tsx,api.ts,outbox.ts,locales/*.json}`, then `agent/ARCHITECTURE.md` and `agent/SUBMISSION_CHECKLIST.md`. The stack is FastAPI + SQLAlchemy/Alembic + PostgreSQL, React/Vite behind Nginx, with Docker Compose on port 8080. **Extend it; do not rewrite it.** `App.tsx` is very large, so put new UI in new component files and make small edits to it.

## What we are building

AWAAZ is a voice-first civic complaint app (hackathon theme: Civic Services). A resident **speaks** about a problem and the app fills in the report; they review it, confirm, and later confirm or dispute the fix. Staff work their queue **in the same app shell**. Judges score: how pressing and widespread the problem is, whether it is truly voice-first, a working build with our own code, and consistency between deck, code, video and app.

## Hard rules (a failure here means the build is rejected)

1. `docker compose up --build` from a clean clone, **with no `.env` file and no keys**, must start everything and show the app on the exposed port. Give every env var a safe default in the compose file. The secret key default must be at least 32 characters, and the DB password default must be URL-safe. Publish the port as `"8080:80"`, not loopback-only.
2. A `.env.example` lists every variable with placeholder values.
3. No real keys are ever committed. Features that need a key show "key not set" and fall back gracefully.
4. The repo stays public. The README must describe exactly what is real, simulated and unsupported.
5. Do not invent real officials, real phone numbers or accuracy claims. All offices and officers are fictional and labelled "Demo data".

## Milestones (in this order)

**M1. Docker runs with no `.env`.** Fix the defaults as above. Test in a fresh temp clone. Acceptance: `curl -s localhost:8080` returns the app, and `/api/v1/health` is OK.

**M2. Real sign-in and sign-up.** Audit the existing auth and make it real: sign-up (name, username or email, password with validation, preferred language EN/HI/TE), sign-in, sign-out, session persistence, clear errors, and 401 handling. Public sign-up creates citizens only. Hide the role shortcuts behind a collapsed "Demo accounts" panel shown only when demo mode is on. Keep Argon2 hashing. Acceptance: a new user can sign up, sign out and sign in again.

**M3. Voice-first citizen screen (the core).** After sign-in, a resident lands on one screen:
- A very large, auto-focused **"Speak or dictate here"** text area. The hint reads: "Hold your Wispr Flow key and speak. Your words appear here." Wispr Flow is system dictation that types into the focused box, so no API is called. Set the `lang` attribute from the user's language.
- A large mic button using the browser SpeechRecognition (`en-IN`, `hi-IN`, `te-IN`) as a fallback, with a clear message when unsupported.
- After the user stops typing or speaking (about 700 ms), call `POST /api/v1/reports/parse`. Fill a compact **review card**: category, subcategory, title, description (the full transcript, editable), urgency, affected count, landmark, location and responsible office. Never overwrite fields the user has edited, and never discard the original transcript.
- Buttons: "Read back" (speechSynthesis), "Add photo" (optional, uses the existing upload), and a big **Submit**. The existing confirm and idempotent submission logic stays.
- Remove or collapse the old multi-step form. The citizen should need only speaking plus two taps.
- Show a badge: "Rule-based parser" or "AI-assisted" depending on the backend, and "Demo data" where relevant.

**M4. Location autofill and demo offices.** Fix "Use my location" (spec in `ARCHITECTURE.md`): geolocation, then `POST /api/v1/geo/resolve`, then fill address, ward, jurisdiction and the responsible office with its fictional officials. Geolocation only works over HTTPS or localhost, so also offer "Pick a demo ward" chips so the flow works on any plain-HTTP judge machine. Seed fictional offices, officers and a short "Related schemes (informational)" list as described in `ARCHITECTURE.md`.

**M5. Role-aware home.** One route, one shell. A citizen sees the Speak screen plus "My reports" (timeline, confirm/dispute). Staff see their queue and the existing assign, inspect, plan and complete actions on the same page. Keep all existing role enforcement. Run `pytest` and `npm test`, and keep them green.

**M6. Deploy to Vercel with Supabase.** Follow the Vercel section of `ARCHITECTURE.md`. Initialise the Supabase DB (migrations and seed) once from your machine. Smoke-test the live URL end to end: sign up, speak, auto-fill, submit, staff action, citizen verify. Put the live URL in the README.

**M7. Final pass.** Update the README (run instructions with no `.env`, Vercel URL, demo accounts, what is simulated). Run the full checklist in `SUBMISSION_CHECKLIST.md`. Push to the default branch.

## Voice-first quality bar

- The fastest path (speak, glance, Submit) takes under 30 seconds and zero typing.
- Everything works with the keyboard alone if there is no mic. Manual edits are always possible.
- Strings come from the EN/HI/TE locale files. Add new keys to all three and keep the sync test passing.
- Large touch targets, 18 px or larger text, strong contrast, and loading, error and empty states.

## Final report (your last message)

List: live URL, repo commit hash, the exact commands you ran for the clean-clone test with results, each milestone's status (done, partial, skipped and why), assumptions you made, and anything the team must do manually (for example setting `OPENROUTER_API_KEY` on Vercel).
