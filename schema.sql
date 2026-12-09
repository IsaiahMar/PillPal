DROP TABLE IF EXISTS messages;
DROP TABLE IF EXISTS conversations;
DROP TABLE IF EXISTS doctor_notes;
DROP TABLE IF EXISTS doctor_reviews;
-- PillPal database schema (SQLite)
-- Prototype only: made-up test data, no real patient information.

DROP TABLE IF EXISTS dose_logs;
DROP TABLE IF EXISTS med_times;
DROP TABLE IF EXISTS medications;
DROP TABLE IF EXISTS emergency_contacts;
DROP TABLE IF EXISTS caregiver_links;
DROP TABLE IF EXISTS doctor_links;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT NOT NULL,
    email         TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('patient', 'caregiver', 'doctor')),
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

-- A patient grants a caregiver permission to view their dashboard.
CREATE TABLE caregiver_links (
    patient_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    caregiver_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (patient_id, caregiver_id)
);

CREATE TABLE medications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    dose            TEXT NOT NULL,              -- e.g. "10 mg"
    pills_per_dose  INTEGER NOT NULL DEFAULT 1,
    pills_remaining INTEGER NOT NULL DEFAULT 0,
    instructions    TEXT NOT NULL DEFAULT '',   -- e.g. "Take with food"
    pill_photo      TEXT,                       -- file name in instance/pill_photos
    imprint         TEXT NOT NULL DEFAULT '',   -- letters/numbers stamped on the pill
    active          INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- One row per daily dose time ("08:00", "20:00", ...)
CREATE TABLE med_times (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    medication_id INTEGER NOT NULL REFERENCES medications(id) ON DELETE CASCADE,
    time_of_day   TEXT NOT NULL,
    UNIQUE (medication_id, time_of_day)
);

-- One row per dose actually taken. The UNIQUE constraint is what
-- prevents a dose from being recorded twice.
CREATE TABLE dose_logs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    medication_id  INTEGER NOT NULL REFERENCES medications(id) ON DELETE CASCADE,
    scheduled_date TEXT NOT NULL,   -- "YYYY-MM-DD"
    scheduled_time TEXT NOT NULL,   -- "HH:MM"
    taken_at       TEXT NOT NULL,   -- ISO timestamp
    UNIQUE (medication_id, scheduled_date, scheduled_time)
);

CREATE TABLE emergency_contacts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    relationship TEXT NOT NULL DEFAULT '',
    phone        TEXT NOT NULL
);

CREATE TABLE doctor_links (
 patient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 doctor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 PRIMARY KEY (patient_id, doctor_id)
);

CREATE TABLE IF NOT EXISTS doctor_notes (
 id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES users(id),
 doctor_id INTEGER NOT NULL REFERENCES users(id), body TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')));
CREATE TABLE IF NOT EXISTS doctor_reviews (
 patient_id INTEGER NOT NULL REFERENCES users(id), doctor_id INTEGER NOT NULL REFERENCES users(id),
 reviewed_at TEXT, follow_up TEXT, PRIMARY KEY(patient_id,doctor_id));

CREATE TABLE IF NOT EXISTS conversations (
 id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES users(id),
 doctor_id INTEGER NOT NULL REFERENCES users(id), medication_id INTEGER REFERENCES medications(id),
 subject TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')));
CREATE TABLE IF NOT EXISTS messages (
 id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 sender_id INTEGER NOT NULL REFERENCES users(id), body TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')), read_at TEXT);
CREATE INDEX IF NOT EXISTS messages_conversation ON messages(conversation_id,id);
