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

python seed.py     # creates the database with demo accounts (erases existing data)
python main.py     # open http://127.0.0.1:5000
```

Demo logins (password `password123`):

| Role      | Email              |
|-----------|--------------------|
| Patient   | pat@example.com    |
| Caregiver | care@example.com   |

To start with an empty database instead, run `flask --app main init-db`.

## Project layout

```
main.py              Flask app: routes, database helpers, dose logic
schema.sql           Database tables (SQLite)
seed.py              Demo data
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
4. **Tests:** Add `pytest` tests for take/undo, the duplicate-dose warning, and caregiver permissions.

## Doctor portal

Run `python migrate_doctors.py` once to upgrade an existing database without erasing records. It creates a backup before updating the user-role constraint. For a fresh sample database, `python seed.py` also creates `doctor@example.com` with password `password123`, assigned to Pat Demo (seeding erases existing data).

Doctors sign in at `/doctor/login` and see only patients linked to their account. Patients manage access through **My doctors** (`/doctors`), using the doctor's email, and can stop sharing at any time. Public signup cannot create doctor accounts. Provision a doctor with `flask --app main create-doctor`. Doctor medication records are read-only; doctor notes still remain in the current tab only. Age and caregiver fields are omitted because they are not part of this record view.

Run regression checks with `python -m unittest discover -s tests -v`.
