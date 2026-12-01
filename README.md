# PillPal

A medication tracker for older adults and the family members who help them.
This is the end-of-semester prototype. It uses **made-up test data only**: never enter real patient information.

## Getting started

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

To start with an empty database instead, run `flask --app main init-db`.

## Machine learning: missed-dose risk prediction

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

### Data: `ml/simulate.py`

Each simulated patient has hidden habits: a baseline adherence level, missing evening doses
(often worse on weekends), missing midday doses, more misses with more pills per day,
streaks of "bad days" (illness or travel, a two-state Markov chain), and adherence slowly
getting worse over time. The model never sees these traits. It only sees which doses were
taken, the same information the real app stores, and has to learn the habits from that.
Default: 400 patients × 90 days ≈ 187,000 doses, 30% missed.

### Features: `ml/features.py`

Time of day, day of week, weekend, doses per day for this medication and in total, pills
per dose, and adherence history: the last 7 days overall and for this medication, the last
14 days for this exact dose, the same weekday over the last 4 weeks, whether it was missed
yesterday, the current streak, and how much history exists. Training and the live app use
**the same feature code**, and a unit test (`test_no_data_leakage`) proves that no feature
looks at the future.

### Results (test set, 60 unseen patients)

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

### Limitations (worth saying in your presentation)

- The model learns the simulator's patterns. Real patients behave differently, so the next
  step would be retraining on consented data from user testing.
- New users have little history, so early predictions rely mostly on time of day and pill burden.
- The app assumes a medication's schedule hasn't changed when it rebuilds past doses.
- The model gives a heads-up, not medical advice, and it never changes a dose.

### Ideas to improve it (team tasks)

- Close more of the gap to the oracle: try new features (for example, "missed any dose
  earlier today"), tune gradient boosting, or detect "bad day" streaks better.
- Calibrate the probabilities (`CalibratedClassifierCV`) and plot a reliability diagram.
- Explain each warning ("You missed 3 of the last 4 Saturday evening doses").
- Use risk to send an extra reminder for high-risk doses (connects to feature #7).

## Mobile app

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

## Project layout

```
main.py              Flask app: routes, database helpers, dose logic
schema.sql           Database tables (SQLite)
seed.py              Demo data (includes 6 weeks of simulated dose history for Pat)
ml/simulate.py       Synthetic patient generator (training data)
ml/features.py       Feature engineering, shared by training and the app
ml/train.py          Trains and evaluates models, saves the best one
ml/predict.py        Scores today's doses inside the app
ml/models/           Saved model (.joblib, not committed) and metrics.json
tests/               pytest tests for the app and the ML pipeline
templates/           HTML pages (Jinja templates)
static/style.css     Large-text, high-contrast styles
instance/pillpal.db  Database file (created automatically, not committed)
```

## Feature checklist (from the scope doc)

| # | Feature | Status |
|---|---------|--------|
| 1 | Patient and caregiver accounts; patient grants caregiver access | ✅ Done |
| 2 | Daily dashboard: taken / due / missed | ✅ Done |
| 3 | Guided add-medication form (name, dose, times) | ✅ Done |
| 4 | Prescription label photo → OCR fills form | ⬜ Weeks 10–12 |
| 5 | One-click "I took it" with already-taken warning | ✅ Done (plus Undo) |
| 6 | Pill count per medication | ✅ Done (decrements on each dose) |
| 7 | Reminder at dose time (email or browser notification) | ⬜ Weeks 7–9 |
| 8 | Caregiver views dashboard; email when a dose is missed | 🟨 Viewing done, email to do |
| 9 | Emergency contacts always visible on dashboard | ✅ Done |
| 10 | Large text, high contrast, big labeled buttons | ✅ Done (keep testing) |
| ML | Missed-dose risk prediction (trained model) | ✅ Done (see above) |

## How it works

- A dose is **due** from its scheduled time, and **missed** 60 minutes after it if it is
  still not marked taken (`MISSED_AFTER_MINUTES` in `main.py`).
- The `dose_logs` table has a unique key on (medication, date, time), so the same dose can
  never be recorded twice, even if someone double-clicks.
- Removing a medication hides it but keeps its dose history.
- Every form includes a CSRF token, and passwords are stored hashed.

## Suggested next steps

1. **Reminders (#7):** JavaScript on the dashboard that asks for notification permission
   and shows a browser notification when a dose becomes due. Email reminders need a
   background job (for example APScheduler) plus an email service.
2. **Missed-dose emails (#8):** The same background job checks for doses that just became
   "missed" and emails linked caregivers. Record what was sent so nobody gets duplicate emails.
3. **Label scanning (#4):** Add an upload field to the medication form, run OCR
   (for example `pytesseract` or EasyOCR), pull out the name, dose and directions with
   simple patterns, and pre-fill the form so the user can check and fix it before saving.
4. **ML:** see "Ideas to improve it" above.
