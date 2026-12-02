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
