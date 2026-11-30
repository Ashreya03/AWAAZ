# Round 2 Submission Checklist

Run this before the final push. The submit button is **final**, so every item must pass first.

## A. Judge rules for the GitHub repo

| Rule | How to verify |
|---|---|
| Repo is public | open it in a private browser window |
| `docker-compose.yml` exists at the repo root | `ls docker-compose.yml` |
| App starts with **no `.env`** and no keys | fresh clone: `git clone <repo> /tmp/awaaz-test && cd /tmp/awaaz-test && docker compose up --build` (no `.env` present) |
| Exposed port shows the app, not a default server page | `curl -s localhost:8080 \| head` shows the AWAAZ HTML; open it in a browser |
| Health endpoint works | `curl -s localhost:8080/api/v1/health` |
| `.env.example` lists every variable | compare against every `os.environ`, `settings.*` and `${...}` in compose |
| No real secrets committed | `git grep -nE "sk-|api[_-]?key|secret" -- . ':!*.lock'` shows only placeholders |
| Own code of about 300+ lines | new files in `services/`, `components/`, `voice.py` far exceed this |
| Key-dependent features degrade gracefully | with no `OPENROUTER_API_KEY`, the badge says "Rule-based parser" |

## B. Product checks (voice-first)

1. Sign up as a new user (Telugu), sign out, sign in again.
2. On the Speak screen, type or dictate: "Pipeline leak near the temple, water is wasting for three days" (also try a Hindi and a Telugu sentence). The review card must auto-fill category, subcategory, description, urgency, landmark and office.
3. "Use my location" fills the address, ward and office. With permission denied or on plain HTTP, the "Pick a demo ward" chips fill the same fields.
4. Edit one field by hand, then change the text. The edited field must not be overwritten.
5. Read back works. Submit shows a reference of the form `AWZ-YYYY-NNNNNN`.
6. Staff flow in the same shell: supervisor assigns, field officer completes with photo, resident confirms or disputes, and the district admin can close only after resident verification.
7. `pytest -q` (backend) and `npm test && npm run build` (frontend) pass.

## C. Live link (optional bonus)

- The Vercel URL opens the main screen without any key. The Supabase DB is initialised.
- Run the product checks B1 to B6 against the live URL.
- Put the URL in the README.

## D. Consistency (judges compare deck, code, video and app)

- README, deck and video must describe the **same** product and the same limits: the parser is rule-based unless a key is set, Wispr Flow is system dictation (not an API integration), offices and officers are fictional demo data, and no government system is connected.
- Do not claim accuracy figures, 22-language support or real integrations in any deliverable.

## E. Other deliverables (separate from the repo)

- YouTube demo video (public or unlisted, within the length limit): follow the script the team prepares.
- Pitch deck PDF (up to 30 pages and 10 MB, only text is read): problem and solution, addressable market, third-party dependencies with cost and availability risks (Wispr Flow subscription, OpenRouter, Nominatim usage limits, Supabase free tier), and go-to-market.
