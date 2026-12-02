"""Reset the database and fill it with made-up demo data.

    python seed.py          # asks before erasing a MySQL database
    python seed.py --yes    # no question

Works with whichever database the app uses (MySQL if DATABASE_URL is set, else SQLite).

Demo logins (password for all: password123)
    patient:   pat@example.com
    caregiver: care@example.com
    doctor:    doctor@example.com  (sign in at /doctor/login)

Pat gets six weeks of simulated dose history with a built-in habit (often missing evening
doses, especially on weekends) so the missed-dose prediction has something to learn from.
"""

import sys
from datetime import date, datetime, timedelta

import numpy as np
from werkzeug.security import generate_password_hash

from main import connect_db, init_db, using_mysql
from ml.simulate import simulate_patient

PASSWORD = "password123"
HISTORY_DAYS = 42

# Pat's hidden habits (see ml/simulate.py for what each one means)
PAT_TRAITS = {
    "base": 2.4, "evening": -1.6, "weekend": 0.0, "weekend_evening": -1.2, "midday": 0.0,
    "burden": 0.0, "fatigue_per_week": 0.0, "bad_enter": 0.03, "bad_stay": 0.5, "bad_effect": -3.0,
}


def seed():
    init_db()
    db = connect_db()
    pw = generate_password_hash(PASSWORD)

    patient_id = db.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'patient')",
        ("Pat Demo", "pat@example.com", pw)).lastrowid
    caregiver_id = db.execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, 'caregiver')",
        ("Casey Demo", "care@example.com", pw)).lastrowid
    db.execute("INSERT INTO caregiver_links (patient_id, caregiver_id) VALUES (?, ?)",
               (patient_id, caregiver_id))

    doctor_id = db.execute("INSERT INTO users (name,email,password_hash,role) VALUES (?,?,?,'doctor')", ('Dr. Taylor Demo','doctor@example.com',pw)).lastrowid
    db.execute('INSERT INTO doctor_links VALUES (?,?)', (patient_id,doctor_id))

    today = date.today()
    start = today - timedelta(days=HISTORY_DAYS)
    added_at = (start - timedelta(days=1)).isoformat() + " 12:00:00"

    meds = [
        # name, dose, pills/dose, pills left, notes, times
        ("Lisinopril", "10 mg", 1, 28, "Blood pressure", ["08:00"]),
        ("Metformin", "500 mg", 1, 10, "Take with food", ["08:00", "18:00"]),
        ("Atorvastatin", "20 mg", 1, 60, "", ["21:00"]),
    ]
    sim_meds = []
    for name, dose, per, left, notes, times in meds:
        med_id = db.execute(
            """INSERT INTO medications (user_id, name, dose, pills_per_dose, pills_remaining, instructions, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""", (patient_id, name, dose, per, left, notes, added_at)).lastrowid
        db.executemany("INSERT INTO med_times (medication_id, time_of_day) VALUES (?, ?)",
                       [(med_id, t) for t in times])
        sim_meds.append({"med_id": med_id, "times": times, "pills_per_dose": per})

    # Past doses: only the taken ones are stored, exactly like real app usage.
    rng = np.random.default_rng(7)
    history = simulate_patient(rng, patient_id, PAT_TRAITS, sim_meds, start, HISTORY_DAYS)
    for row in history:
        if row["taken"]:
            when = datetime.combine(row["date"], datetime.strptime(row["time"], "%H:%M").time())
            when += timedelta(minutes=int(rng.integers(0, 45)))
            db.execute(
                "INSERT INTO dose_logs (medication_id, scheduled_date, scheduled_time, taken_at) VALUES (?, ?, ?, ?)",
                (row["med_id"], row["date"].isoformat(), row["time"], when.isoformat(timespec="seconds")))

    db.execute("INSERT INTO emergency_contacts (user_id, name, relationship, phone) VALUES (?, ?, ?, ?)",
               (patient_id, "Casey Demo", "Daughter", "555-0100"))
    db.commit()
    db.close()
    taken = sum(r["taken"] for r in history)
    print(f"Seeded demo data with {HISTORY_DAYS} days of history "
          f"({taken}/{len(history)} doses taken).")
    print("Log in as pat@example.com or care@example.com /", PASSWORD)


if __name__ == "__main__":
    if using_mysql() and "--yes" not in sys.argv:
        answer = input("This ERASES all PillPal data in the MySQL database and loads demo data. Continue? [y/N] ")
        if answer.strip().lower() not in ("y", "yes"):
            sys.exit("Cancelled. Nothing was changed.")
    seed()
