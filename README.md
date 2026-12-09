# PillPal

Medication reminders, dose tracking, and caregiver peace of mind, designed for older adults.

> Class prototype: use **made-up test data only**, never real patient information.

This repo currently holds **two builds of PillPal**. They live in separate files and don't affect each other. The team will pick one to carry forward.

| | Version A: FastAPI + Astro | Version B: Flask |
|---|---|---|
| Where | `backend/`, `frontend/` | `main.py`, `templates/`, `static/`, `schema.sql`, `seed.py` |
| Run | see [Version A](#version-a-fastapi--astro) | `python seed.py && python main.py` → http://127.0.0.1:5000 |
| Demo logins | rose@ / dana@ / doctor@example.com, password `pillpal123` | pat@ / care@example.com, password `password123` |

---

## Version A: FastAPI + Astro

**Stack:** Astro (static pages + React islands) · Tailwind v4 · React Three Fiber (3D) · FastAPI (Python) · Supabase (Auth + Postgres)

### Quick demo (no Supabase needed)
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
| doctor@example.com | Doctor, at **/doctor/signin** (Rose already shares her records with them) |

Demo mode is for local use only. It's off unless `DEV_LOGIN=true` is set.

### Phone call reminders with "press 1"
1. In `backend/.env` set `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_FROM_NUMBER` (see `.env.example`).
   On a Twilio trial account, first add your own number under **Verified Caller IDs**.
2. To let people press 1 to mark a dose taken, Twilio must be able to reach the API. Start a tunnel
   (`brew install cloudflared`, then `cloudflared tunnel --url http://localhost:8000`) and set
   `PUBLIC_API_URL` to the `https://….trycloudflare.com` address it prints. Restart the API.
3. On **Reminders**, save and verify your number, then use **Call me now**, or add a medicine due in a
   minute. The call reads the medicine out; press 1 and it shows as taken on **Today**.

Trial accounts play a short Twilio message first and ask you to press a key before PillPal speaks.

### Try it on your phone (camera label scan)
Phones only allow the camera on `https` pages, so there is a phone mode that serves the app over
https on your Wi-Fi and passes API calls through to the backend:
```bash
cd frontend
PUBLIC_DEV_LOGIN=true API_PROXY_TARGET=http://localhost:8000 npm run dev:phone -- --ignore-lock
```
Open the **Network** address it prints (e.g. `https://192.168.1.20:4321`) on a phone on the same Wi-Fi.
The certificate is self-signed, so tap through the warning once ("Show details → visit this website"
on iPhone, "Advanced → Proceed" on Android). `--ignore-lock` lets it run next to a normal `npm run dev`.


### First-time setup

#### 1. Supabase (one person does this, then shares the keys privately with the team)
1. Create a free project at <https://supabase.com>.
2. **Authentication → Providers → Email**: keep enabled. For faster testing you can turn off
   "Confirm email".
3. From **Project Settings → API** copy the **Project URL** and the **anon/publishable key**.
4. From **Project Settings → Database → Connection string** copy the **Session pooler** URI
   (optional: skip it to use a local SQLite file while developing).

#### 2. Backend
Requires [uv](https://docs.astral.sh/uv/) (`brew install uv` or `pip install uv`).
```bash
cd backend
cp .env.example .env        # fill in SUPABASE_URL (and DATABASE_URL if using Supabase Postgres)
uv sync
uv run uvicorn app.main:app --reload
```
API docs: <http://localhost:8000/docs>. Tables are created automatically on startup.

#### 3. Frontend
Requires Node 20+.
```bash
cd frontend
cp .env.example .env        # fill in PUBLIC_SUPABASE_URL and PUBLIC_SUPABASE_ANON_KEY
npm install
npm run dev
```
Open <http://localhost:5173>.

#### Tests
```bash
cd backend && uv run pytest
```

### How it works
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

### Feature status (scope doc numbering)
| # | Feature | Status |
|---|---|---|
| 1 | Patient & caregiver accounts | ✅ accounts · ✅ caregiver invites (email link, 7-day expiry) |
| 2 | Daily dashboard | ✅ |
| 3 | Guided add-medication form | ✅ |
| 4 | Prescription label scan (OCR) | ✅ photo is read in the browser, then pre-fills the form for review |
| 5 | One-click dose + double-dose warning | ✅ |
| 6 | Pills-left count | ✅ |
| 7 | Reminders (phone call / email / browser) | ✅ |
| 8 | Caregiver view + missed-dose email | ✅ |
| 9 | Emergency contacts on every page | ✅ |
| 10 | Large text, high contrast, big buttons | ✅ |

### Reminders, caregivers and label scan

**Database.** Everything is saved in a real database: by default the SQLite file `backend/pillpal.db`
(created on first start, git-ignored), or Supabase Postgres when `DATABASE_URL` is set. New tables:
`reminder_settings` (phone number and choices), `notifications` (every call/email sent, also used to
make sure a dose is only announced once) and `care_invites`.

**Reminders (`/reminders`).** A patient saves a phone number and switches on any of:
- **Phone call**: at each dose time PillPal calls the number and a voice says which medicine to take
  (doses at the same time share one call). "Call me now to test" rings straight away. **Demo** rings straight away with the real reminder for your next dose today (and press 1 marks it taken), so you can show a reminder without waiting for its time.
  The number must be **verified** first: PillPal calls it and reads out a 6-digit code to type in
  (in simulated mode the code is shown on screen instead). Only ordinary landline and mobile numbers in `CALL_REGIONS` (default US and Canada) can be called, at most `MAX_CALLS_PER_DAY` (30) per patient.
- **Email** to the account's address.
- **Browser notification** on that device, while PillPal is open in a tab.

A background job inside the API server (`app/services/reminders.py`, every 30 s) sends them. Calls use
[Twilio Voice](https://www.twilio.com/docs/voice); email uses any SMTP server. **Until you add
credentials, both run in simulated mode**: nothing is really sent, but each call/email is recorded and
shown under "Recent activity", so the whole flow can be demoed. To make phones really ring, put
`TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` and `TWILIO_FROM_NUMBER` in `backend/.env` (see
`.env.example`) and restart. Twilio trial accounts can only call numbers verified in the Twilio console.

**Caregivers (`/caregivers`).** A patient invites a caregiver by email (at most 10 invitation emails
a day). The caregiver opens the private link and gets a read-only view of the
patient's day, medicines and 7-day history. If a dose goes `MISSED_AFTER_MINUTES` (60) without being
marked taken, each caregiver gets one email. The patient can remove a caregiver at any time.
Access is granted only through the link, never just because an account uses the invited email
(sign-up emails can be unconfirmed). The one exception is the built-in demo accounts: as Rose invite
`dana@example.com`, then sign in as Dana and accept on her home page.

**Label scan (Add a medicine → "Scan a label").** The photo is read on the device with
[tesseract.js](https://github.com/naptha/tesseract.js) (it is never uploaded; the first scan downloads
the OCR engine from a CDN). The text goes to `POST /api/medications/parse-label`
(`app/services/label.py`), which picks out the name, strength, directions, quantity and times to
pre-fill the form. The person always reviews before saving.

**Optional: read the photo with Google Gemini.** Set `GEMINI_API_KEY` on the backend and the photo is
sent to Gemini instead (`app/services/label_ai.py`), which reads curved bottles and poor light much
better. The page tells the person the photo is sent to Google before they take it, PillPal does not
store the photo, and if Gemini is unavailable the app falls back to reading on the device.

| Endpoint | Purpose |
|---|---|
| `GET/PUT /api/reminders`, `POST /api/reminders/test-call` | Reminder settings and test call (patient) |
| `POST /api/reminders/demo-call` | Call now with the reminder for the next dose today (patient) |
| `POST /api/reminders/verify`, `POST /api/reminders/verify/confirm` | Prove the phone number is yours |
| `GET/POST /api/caregivers`, `DELETE /api/caregivers/{id}` | Invite / remove caregivers (patient) |
| `GET /api/care/invites`, `POST /api/care/invites/{id}/accept`, `POST /api/care/accept` | Accept an invitation (caregiver) |
| `GET /api/care/patients`, `GET /api/care/patients/{id}` | Read-only patient record (caregiver) |
| `POST /api/medications/parse-label` | OCR text → draft medicine |
| `GET /api/medications/label-reader`, `POST /api/medications/scan-label` | Whether photos are read by Gemini here; label photo → draft medicine |

Not built yet: confirming a dose by pressing a key during the call (needs a public webhook URL for Twilio).

### Frontend structure (Astro)
| Path | What it is |
|---|---|
| `src/pages/*.astro` | One file per URL: `/`, `/signin`, `/signup`, `/welcome`, `/today`, `/medicines`, `/medicines/new`, `/medicines/edit?id=`, `/contacts` |
| `src/app/AppPage.jsx` | The React island every signed-in page mounts: auth check, then top navbar + the screen |
| `src/app/screens/` | Today, Medicines, MedicineForm, Contacts, Reminders, Caregivers, CaregiverHome, MyDoctors, DoctorPortal |
| `src/three/` | 3D: blister pack (Today, front page) and capsule (sign-in). Lazy-loaded, hidden from screen readers |
| `src/styles.css` | Design tokens (`@theme`) and the few shared classes: `btn`, `panel`, `field`, `notice` |

Page changes use Astro view transitions (`<ClientRouter />` in `layouts/Base.astro`).

### Design system (clinical clean)
- Warm-white canvas `#FAFAF7`, white panels with 1px `#E7E5DF` borders, no gradients or glow.
- One brand colour, deep teal `#0F766E`. Status colours (green/amber/red) always come with a text label.
- One typeface: **Atkinson Hyperlegible Next**, designed for low-vision readers. Body text 16px.
- 3D is used once per page as the hero (blister pack), never as decoration.
- The weekly chart follows the dataviz checklist: one validated hue (`#0D9488`), hover tooltips, and a screen-reader table.
- Each medicine has a fixed capsule colour (`src/lib/colors.js`) used everywhere it appears.

### Team workflow
- Branch per feature → pull request → one teammate reviews → merge to `main`.
- Never commit `.env` / `.env.local` (already in `.gitignore`).
- Before real data: replace `create_all` with Alembic migrations.

---

## Version B: Flask

A medication tracker for older adults and the family members who help them.

### Getting started

You need Python 3.10 or newer.

```bash
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt

python -m ml.train # trains the missed-dose model (about 15 seconds)
python seed.py     # creates the database with demo accounts (erases existing data)
python main.py     # open http://127.0.0.1:5000
python -m pytest   # runs the tests
```

Demo logins (password `password123`):

| Role      | Email              |
|-----------|--------------------|
| Patient   | pat@example.com    |
| Caregiver | care@example.com   |
| Doctor    | doctor@example.com (sign in at `/doctor/login`) |

To start with an empty database instead, run `flask --app main init-db`.

### Database: SQLite or MySQL

PillPal runs on either database, with the same code:

- **SQLite (default):** nothing to install. Data lives in `instance/pillpal.db`.
- **MySQL 8:** set it up once with

  ```bash
  python setup_mysql.py
  ```

  It asks for your MySQL root password (typed in your terminal, never saved), creates a
  `pillpal` database plus a `pillpal` MySQL login just for the app, saves the connection in
  `.env` as `DATABASE_URL`, and creates the tables (`schema_mysql.sql`) with demo data.
  After that, `python main.py` uses MySQL and prints `Database: MySQL` when it starts.
  You can browse the tables in MySQL Workbench under the `pillpal` schema.

To switch back to SQLite, delete or comment out `DATABASE_URL` in `.env`. See `.env.example`
for the format. How it works: `db.py` turns the app's SQL into MySQL syntax where the two
differ (`?` → `%s`, `INSERT OR IGNORE` → `INSERT IGNORE`), and rows behave the same on both.

`python -m pytest` always uses a temporary SQLite file, never your MySQL data, because tests
erase their database. `migrate_doctors.py` is SQLite-only. MySQL databases created by
`setup_mysql.py` already include the doctor tables.

### Machine learning: missed-dose risk prediction

PillPal predicts which of today's doses a patient is likely to **miss**, before it happens.
A high-risk dose gets a "Heads up: this is a dose you sometimes miss" note on the patient's
dashboard, and caregivers see "1 later today likely to be missed" so they can call ahead.

| | |
|---|---|
| **Task** | Binary classification: P(dose is missed) for each scheduled dose |
| **Data** | Simulated dose histories (the prototype may not use real patient data) |
| **Features** | 13 features built only from the dose schedule and past behavior (below) |
| **Models** | Logistic regression and gradient boosting, compared with 2 baselines and an oracle |
| **Split** | By patient, 70 / 15 / 15: test patients are never seen in training |
| **Main metric** | PR-AUC (good for imbalanced classes: most doses are taken) |

#### Data: `ml/simulate.py`

Each simulated patient has hidden habits: a baseline adherence level, missing evening doses
(often worse on weekends), missing midday doses, more misses with more pills per day,
streaks of "bad days" (illness or travel, a two-state Markov chain), and adherence slowly
getting worse over time. The model never sees these traits. It only sees which doses were
taken, the same information the real app stores, and has to learn the habits from that.
Default: 400 patients × 90 days ≈ 187,000 doses, 30% missed.

#### Features: `ml/features.py`

Time of day, day of week, weekend, doses per day for this medication and in total, pills
per dose, and adherence history: the last 7 days overall and for this medication, the last
14 days for this exact dose, the same weekday over the last 4 weeks, whether it was missed
yesterday, the current streak, and how much history exists. Training and the live app use
**the same feature code**, and a unit test (`test_no_data_leakage`) proves that no feature
looks at the future.

#### Results (test set, 60 unseen patients)

| Model | PR-AUC | ROC-AUC | Brier ↓ | F1 |
|---|---|---|---|---|
| Baseline: always predict the average | 0.295 | 0.500 | 0.208 | 0.456 |
| Baseline: "missed it recently → will miss it again" | 0.458 | 0.693 | 0.194 | 0.520 |
| Gradient boosting | 0.503 | 0.717 | 0.183 | 0.537 |
| **Logistic regression (deployed)** | **0.504** | **0.719** | **0.183** | **0.538** |
| Oracle: the simulator's true probabilities | 0.653 | 0.797 | 0.156 | 0.603 |

Misses are partly random, so no model can reach 1.0. The **oracle** shows the best score
possible on this data. The deployed model closes about 58% of the gap between guessing and
that ceiling. The most important features are recent overall adherence, this dose's recent
adherence, and whether it was missed yesterday. The full numbers are in
`ml/models/metrics.json`, written by every training run.

#### Limitations (worth saying in your presentation)

- The model learns the simulator's patterns. Real patients behave differently, so the next
  step would be retraining on consented data from user testing.
- New users have little history, so early predictions rely mostly on time of day and pill burden.
- The app assumes a medication's schedule hasn't changed when it rebuilds past doses.
- The model gives a heads-up, not medical advice, and it never changes a dose.

#### Ideas to improve it (team tasks)

- Close more of the gap to the oracle: try new features (for example, "missed any dose
  earlier today"), tune gradient boosting, or detect "bad day" streaks better.
- Calibrate the probabilities (`CalibratedClassifierCV`) and plot a reliability diagram.
- Explain each warning ("You missed 3 of the last 4 Saturday evening doses").
- Use risk to send an extra reminder for high-risk doses (connects to feature #7).

### Medication data: FDA NDC Directory

The add-medication form suggests **real medication names** as you type, and then shows the
strengths that medication comes in as one-tap buttons. Typos are caught too ("lisinoprl" →
*Did you mean Lisinopril?*). The data is the FDA's National Drug Code Directory (public
domain), reduced from about 117,000 product listings to about 11,000 generic and brand
names in `drugdata/drugs.csv`. See [drugdata/README.md](drugdata/README.md) for how it was
built and its limits. Refresh it with `python -m drugdata.build`.

The typo-tolerant matching (`drugdata.lookup.closest`) is also what label scanning (#4)
can use to correct names the text recognition misreads.

### Pill bottle check (camera)

Before taking a dose, the patient can tap **📷 Check bottle** (on each dose) or **📷 Check a
pill bottle** (top of the dashboard) and photograph the pharmacy label. On a phone this opens
the camera.

1. **The phone reads the label.** [Tesseract.js](https://github.com/naptha/tesseract.js) runs
   text recognition inside the browser, so **the photo never leaves the phone**. Only the text
   is sent to PillPal.
2. **PillPal compares the text** with the patient's medications (`drugdata/labelcheck.py`):
   - ✅ right medication, and the strength matches → shows the **I took it** button
   - ⚠️ wrong bottle → "this is your Metformin, you're looking for Lisinopril"
   - ⚠️ right drug but wrong strength ("label says 20 mg, schedule says 10 mg")
   - ⚠️ combination pill ("this label also lists Hydrochlorothiazide")
   - ⚠️ a drug that isn't on the patient's list (named using the FDA list)
   - ❓ couldn't read it → tips for a better photo
   It tolerates OCR typos ("LISINOPRL 1O MG") and knows brand ↔ generic names (Zestril =
   Lisinopril) from the FDA data.

It reads **labels, not loose pills**. Identifying a pill from a photo is unreliable, so it is
out of scope (see the scope doc). The page says PillPal can misread labels and to ask a
pharmacist if anything looks wrong. Tests: `tests/test_labelcheck.py`.

### Pill photos (what each pill looks like)

On the add/edit medication form, **📷 Add a photo of the pill** opens the camera. The patient
can also type the **imprint**, the letters or numbers stamped on the pill (e.g. "M 20").
The photo and imprint then show on each dose card, on the pill bottle check page ("Your
Atorvastatin pill should look like this"), to linked caregivers, and in the doctor portal.

- Photos are saved in `instance/pill_photos/` (not committed). The database stores only the
  file name, so this works the same on SQLite and MySQL.
- The server re-saves every upload with Pillow: it checks the file really is a picture,
  shrinks it to 1000 px, and removes hidden data such as GPS location. Uploads over 15 MB are
  refused. The phone also shrinks photos before uploading, so they're fast on mobile data.
- Photos are served from `/medications/<id>/photo`, only to the patient, a linked caregiver
  or a linked doctor. Anyone else gets "not found".
- Older databases get the new `pill_photo` and `imprint` columns automatically the first time
  the app starts (`db.add_missing_columns`). Your data is kept.
- Use photos of demo pills only; the scope doc says no real patient data.

Tests: `tests/test_pill_photos.py`.

On a phone, the camera works over plain `http://` (for example with `python main.py --phone`
on a hotspot). The text reader downloads about 5 MB the first time, so the phone needs internet.

### Mobile app

PillPal is a **Progressive Web App (PWA)**: the same website can be installed on a phone's
home screen, where it opens full-screen with its own icon and a bottom tab bar.

**Try it on your phone (same Wi-Fi as your computer):**

```bash
python main.py --phone
```

Open the address it prints (for example `http://192.168.1.20:5000`) in your phone's browser.
If Windows asks about the firewall, allow access on **private networks**.

**Install it as an app:** phones only allow full app install over **HTTPS**. For a quick
HTTPS link, run a free tunnel in a second terminal while `python main.py` is running:

```bash
cloudflared tunnel --url http://localhost:5000
```

([Install cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/).)
Anyone with the link can reach the site while the tunnel runs, so use demo data only.
Open the `https://...trycloudflare.com` link on the phone, then:

- **Android (Chrome):** tap **Install PillPal** in the banner, or ⋮ menu → *Install app*.
- **iPhone (Safari):** tap **Share** → *Add to Home Screen*.

The PWA files are `static/manifest.webmanifest`, `static/sw.js` (service worker),
`static/app.js` (install banner) and `static/icons/`. Pages are never served from cache, so
medication status is always current. Offline, the app shows a "No internet" page instead.

### Project layout

```
main.py              Flask app: routes, database helpers, dose logic
schema.sql           Database tables (SQLite)
seed.py              Demo data (includes 6 weeks of simulated dose history for Pat)
ml/simulate.py       Synthetic patient generator (training data)
ml/features.py       Feature engineering, shared by training and the app
ml/train.py          Trains and evaluates models, saves the best one
ml/predict.py        Scores today's doses inside the app
ml/models/           Saved model (.joblib, not committed) and metrics.json
db.py                Database connection: MySQL (DATABASE_URL in .env) or SQLite
schema_mysql.sql     MySQL version of schema.sql
setup_mysql.py       One-time MySQL setup (database, app login, .env, tables)
drugdata/            FDA medication list (drugs.csv), its build script and search code
drugdata/labelcheck.py  Pill bottle check: label text -> right medication / strength?
tests/               pytest tests for the app, the ML pipeline and the drug list
templates/           HTML pages (Jinja templates)
static/style.css     Large-text, high-contrast styles
instance/pillpal.db  Database file (created automatically, not committed)
instance/pill_photos/ Pill photos uploaded on the medication form (not committed)
```

### Feature checklist (from the scope doc)

| # | Feature | Status |
|---|---------|--------|
| 1 | Patient and caregiver accounts; patient grants caregiver access | ✅ Done |
| 2 | Daily dashboard: taken / due / missed | ✅ Done |
| 3 | Guided add-medication form (name, dose, times) | ✅ Done, with FDA name suggestions and strength buttons |
| 4 | Prescription label photo → OCR | 🟨 Pill bottle check done (photo → right medication?). Pre-filling the add form still to do |
| 5 | One-click "I took it" with already-taken warning | ✅ Done (plus Undo) |
| 6 | Pill count per medication | ✅ Done (decrements on each dose) |
| 7 | Reminder at dose time (email or browser notification) | ⬜ Weeks 7–9 |
| 8 | Caregiver views dashboard; email when a dose is missed | 🟨 Viewing done, email to do |
| 9 | Emergency contacts always visible on dashboard | ✅ Done |
| 10 | Large text, high contrast, big labeled buttons | ✅ Done (keep testing) |
| ML | Missed-dose risk prediction (trained model) | ✅ Done (see above) |

### How it works

- A dose is **due** from its scheduled time, and **missed** 60 minutes after it if it is
  still not marked taken (`MISSED_AFTER_MINUTES` in `main.py`).
- The `dose_logs` table has a unique key on (medication, date, time), so the same dose can
  never be recorded twice, even if someone double-clicks.
- Removing a medication hides it but keeps its dose history.
- Every form includes a CSRF token, and passwords are stored hashed.

### Suggested next steps

1. **Reminders (#7):** JavaScript on the dashboard that asks for notification permission
   and shows a browser notification when a dose becomes due. Email reminders need a
   background job (for example APScheduler) plus an email service.
2. **Missed-dose emails (#8):** The same background job checks for doses that just became
   "missed" and emails linked caregivers. Record what was sent so nobody gets duplicate emails.
3. **Label scanning (#4):** Add an upload field to the medication form, run OCR
   (for example `pytesseract` or EasyOCR), pull out the name, dose and directions with
   simple patterns, and pre-fill the form so the user can check and fix it before saving.
4. **ML:** see "Ideas to improve it" above.

### Doctor portal (Version A)

- Doctors sign in at `/doctor/signin` (linked from the normal sign-in page) and land on `/doctor`: today's doses, medicines, pill supply and 7-day adherence for each patient who shared with them. Everything is read-only.
- Patients share or stop sharing from **Doctors** (`/doctors`) in the top navbar, using the doctor's email.
- Public signup can't create doctors. Have the doctor sign up and finish the welcome step, then run `cd backend && uv run python -m app.make_doctor doctor@clinic.example`.
- API: `GET/POST /api/doctors`, `DELETE /api/doctors/{id}` (patient); `GET /api/doctor/patients`, `GET /api/doctor/patients/{id}` (doctor).

### Doctor portal (Version B: Flask)

Run `python migrate_doctors.py` once to upgrade an existing database without erasing records. It creates a backup before updating the user-role constraint. For a fresh sample database, `python seed.py` also creates `doctor@example.com` with password `password123`, assigned to Pat Demo (seeding erases existing data).

Doctors sign in at `/doctor/login` and see only patients linked to their account. Patients manage access through **My doctors** (`/doctors`), using the doctor's email, and can stop sharing at any time. Public signup cannot create doctor accounts. Provision a doctor with `flask --app main create-doctor`. Doctor medication records are read-only; doctor notes are stored privately for their author with timestamps. Age and caregiver fields are omitted because they are not part of this record view.

Run all Version B tests (app, ML and doctor portal) with `python -m pytest`.

### Doctor follow-up workflow
Run `python migrate_doctors.py` before using the new notes and review controls with an existing database. The additive migration preserves records and can be run repeatedly. Doctors can save private patient notes, review recorded dose confirmations for 7 or 30 days, and mark a record reviewed with an optional follow-up date. Reviews never change dose confirmations. Historical schedules are not stored, so history lists actual confirmation records rather than reconstructing missed doses. Revoking a patient assignment blocks all notes/history/review endpoints. Follow-up dates are recorded only; they do not send reminders.

### Patient–doctor messages

Run `python migrate_doctors.py` to add conversations and message tables without resetting data. `/messages` is available to patients and doctors from their navigation. Patients start general questions or link one of their active medications; only the selected assigned doctor can read and reply. Each participant sees unread counts. The page refreshes every 15 seconds while visible, and offers manual refresh. Assignment revocation blocks viewing, replying, and read updates. Messages are plain text, persist in SQLite, and are separate from private doctor notes. No email notifications or attachments are included. Messages are not monitored for emergencies.
