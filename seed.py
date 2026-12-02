"""Reset the database and fill it with made-up demo data.

    python seed.py

Demo logins (password for both: password123)
    patient:   pat@example.com
    caregiver: care@example.com
"""

import sqlite3

from werkzeug.security import generate_password_hash

from main import app, init_db

PASSWORD = "password123"


def seed():
    init_db()
    db = sqlite3.connect(app.config["DATABASE"])
    db.execute("PRAGMA foreign_keys = ON")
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

    meds = [
        # name, dose, pills/dose, pills left, notes, times
        ("Lisinopril", "10 mg", 1, 28, "Blood pressure", ["08:00"]),
        ("Metformin", "500 mg", 1, 10, "Take with food", ["08:00", "18:00"]),
        ("Atorvastatin", "20 mg", 1, 60, "", ["21:00"]),
    ]
    for name, dose, per, left, notes, times in meds:
        med_id = db.execute(
            """INSERT INTO medications (user_id, name, dose, pills_per_dose, pills_remaining, instructions)
               VALUES (?, ?, ?, ?, ?, ?)""", (patient_id, name, dose, per, left, notes)).lastrowid
        db.executemany("INSERT INTO med_times (medication_id, time_of_day) VALUES (?, ?)",
                       [(med_id, t) for t in times])

    db.execute("INSERT INTO emergency_contacts (user_id, name, relationship, phone) VALUES (?, ?, ?, ?)",
               (patient_id, "Casey Demo", "Daughter", "555-0100"))
    db.commit()
    db.close()
    print("Seeded demo data. Log in as pat@example.com or care@example.com /", PASSWORD)


if __name__ == "__main__":
    seed()
