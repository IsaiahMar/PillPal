# PillPal

Doctor dashboard classroom prototype built with Flask, HTML, CSS, and JavaScript.

## Run locally

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Open http://127.0.0.1:5000/doctor.

## Included

- Patient search and status filtering
- Patient selection with sample medication inventory and recorded activity
- Summary counts for the fixed sample day
- Patient-specific demo notes retained only in the current tab's memory
- Responsive interface with keyboard-accessible controls

All patient names and medication records are synthetic. The sample medication lists and activity are illustrative excerpts, not full daily histories. Doses are user-reported confirmations, not verified ingestion. Notes clear on reload. This prototype does not authenticate doctors, enforce patient assignments, modify prescriptions, contact patients, or connect to the team database.  It binds to localhost by default and must not be deployed with real patient data. Integrate server-side authentication and authorization before adding real records.

## Patient registration

The Add patient dialog is UI-only. Submitting it displays a not-connected message without creating a record, making a network request, or storing the form data. Closing the dialog clears its fields. Patient cards use static synthetic fixtures. There are no patient API endpoints, database connections, or background refresh requests. Any SQLite file created by an earlier version is unused and remains ignored by Git.
