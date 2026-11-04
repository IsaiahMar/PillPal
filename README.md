# PillPal

Medication reminders, dose tracking, and caregiver peace of mind, designed for older adults.

**Stack:** Astro (static pages + React islands) · Tailwind v4 · React Three Fiber (3D) · FastAPI (Python) · Supabase (Auth + Postgres)

```
frontend/  Astro site. Static marketing pages; signed-in pages are React islands that talk to the API.
backend/   FastAPI app. Verifies the Supabase login token on every request.
```

> Class prototype: use **made-up test data only**, never real patient information.

## Quick demo (no Supabase needed)
```bash
# terminal 1
cd backend && uv sync
DEV_LOGIN=true SUPABASE_JWT_SECRET=any-long-random-string-for-local-demos uv run uvicorn app.main:app --reload
# terminal 2
cd frontend && npm install
PUBLIC_DEV_LOGIN=true npm run dev
```
Open <http://localhost:5173> and sign in with a demo account (password **pillpal123**):

| Email | Who |
|---|---|
| rose@example.com | Patient (add medicines to see the 3D dashboard) |
| dana@example.com | Caregiver |

Demo mode is for local use only. It's off unless `DEV_LOGIN=true` is set.

## First-time setup

### 1. Supabase (one person does this, then shares the keys privately with the team)
1. Create a free project at <https://supabase.com>.
2. **Authentication → Providers → Email**: keep enabled. For faster testing you can turn off
   "Confirm email".
3. From **Project Settings → API** copy the **Project URL** and the **anon/publishable key**.
4. From **Project Settings → Database → Connection string** copy the **Session pooler** URI
   (optional: skip it to use a local SQLite file while developing).

### 2. Backend
Requires [uv](https://docs.astral.sh/uv/) (`brew install uv` or `pip install uv`).
```bash
cd backend
cp .env.example .env        # fill in SUPABASE_URL (and DATABASE_URL if using Supabase Postgres)
uv sync
uv run uvicorn app.main:app --reload
```
API docs: <http://localhost:8000/docs>. Tables are created automatically on startup.

### 3. Frontend
Requires Node 20+.
```bash
cd frontend
cp .env.example .env        # fill in PUBLIC_SUPABASE_URL and PUBLIC_SUPABASE_ANON_KEY
npm install
npm run dev
```
Open <http://localhost:5173>.

### Tests
```bash
cd backend && uv run pytest
```

## How it works
- **Login:** Supabase handles sign-up, sign-in and password reset. The frontend sends the
  access token to the API as `Authorization: Bearer …`; `backend/app/auth.py` verifies it.
- **Profiles:** first login → "Welcome" page → `PUT /api/me` stores name, role
  (patient/caregiver) and time zone.
- **Doses:** each medicine has schedule times. `GET /api/today` creates that day's
  `DoseEvent` rows (one per medicine per time) in the patient's time zone. A unique constraint
  plus a conditional update make double-logging impossible; a second "take" returns
  `409 "You already took this dose at 8:02 AM."`
- **Pill counts:** taking a dose subtracts `pills_per_dose` (never below 0); Undo restores
  exactly what was subtracted.
- **Times:** everything is stored in UTC and shown in the patient's time zone.

| Endpoint | What it does |
|---|---|
| `GET/PUT /api/me` | Read / create profile |
| `GET/POST /api/medications`, `GET/PUT/DELETE /api/medications/{id}` | Manage medicines |
| `GET /api/today` | Today's doses with status: taken / due / missed / upcoming |
| `POST /api/doses/{id}/take`, `/undo` | Log or undo a dose |
| `GET/POST /api/contacts`, `DELETE /api/contacts/{id}` | Emergency contacts |

## Feature status (scope doc numbering)
| # | Feature | Status |
|---|---|---|
| 1 | Patient & caregiver accounts | ✅ accounts · ⏳ caregiver invites (weeks 10–12) |
| 2 | Daily dashboard | ✅ |
| 3 | Guided add-medication form | ✅ |
| 4 | Prescription label scan (OCR) | ⏳ weeks 10–12 |
| 5 | One-click dose + double-dose warning | ✅ |
| 6 | Pills-left count | ✅ |
| 7 | Reminders (email / browser) | ⏳ weeks 7–9 |
| 8 | Caregiver view + missed-dose email | ⏳ weeks 10–12 (`CareLink`, `caregiver_notified_at` already in schema) |
| 9 | Emergency contacts on every page | ✅ |
| 10 | Large text, high contrast, big buttons | ✅ |

## Frontend structure (Astro)
| Path | What it is |
|---|---|
| `src/pages/*.astro` | One file per URL: `/`, `/signin`, `/signup`, `/welcome`, `/today`, `/medicines`, `/medicines/new`, `/medicines/edit?id=`, `/contacts` |
| `src/app/AppPage.jsx` | The React island every signed-in page mounts: auth check, then top navbar + the screen |
| `src/app/screens/` | Today, Medicines, MedicineForm, Contacts |
| `src/three/` | 3D: blister pack (Today, front page) and capsule (sign-in). Lazy-loaded, hidden from screen readers |
| `src/styles.css` | Design tokens (`@theme`) and the few shared classes: `btn`, `panel`, `field`, `notice` |

Page changes use Astro view transitions (`<ClientRouter />` in `layouts/Base.astro`).

## Design system (clinical clean)
- Warm-white canvas `#FAFAF7`, white panels with 1px `#E7E5DF` borders, no gradients or glow.
- One brand colour, deep teal `#0F766E`. Status colours (green/amber/red) always come with a text label.
- One typeface: **Atkinson Hyperlegible Next**, designed for low-vision readers. Body text 16px.
- 3D is used once per page as the hero (blister pack), never as decoration.
- The weekly chart follows the dataviz checklist: one validated hue (`#0D9488`), hover tooltips, and a screen-reader table.
- Each medicine has a fixed capsule colour (`src/lib/colors.js`) used everywhere it appears.

## Team workflow
- Branch per feature → pull request → one teammate reviews → merge to `main`.
- Never commit `.env` / `.env.local` (already in `.gitignore`).
- Before real data: replace `create_all` with Alembic migrations.
