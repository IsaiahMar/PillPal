-- PillPal database schema for MySQL 8.0+ (same tables as schema.sql, which is for SQLite).
-- Prototype only: made-up test data, no real patient information.
-- Creates the tables inside the current database. Running it again ERASES all PillPal data.

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS messages;
DROP TABLE IF EXISTS conversations;
DROP TABLE IF EXISTS doctor_notes;
DROP TABLE IF EXISTS doctor_reviews;
DROP TABLE IF EXISTS dose_logs;
DROP TABLE IF EXISTS med_times;
DROP TABLE IF EXISTS medications;
DROP TABLE IF EXISTS emergency_contacts;
DROP TABLE IF EXISTS caregiver_links;
DROP TABLE IF EXISTS doctor_links;
DROP TABLE IF EXISTS users;
SET FOREIGN_KEY_CHECKS = 1;

CREATE TABLE users (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(255) NOT NULL,
    email         VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role          VARCHAR(20)  NOT NULL CHECK (role IN ('patient', 'caregiver', 'doctor')),
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- A patient grants a caregiver permission to view their dashboard.
CREATE TABLE caregiver_links (
    patient_id   INT NOT NULL,
    caregiver_id INT NOT NULL,
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (patient_id, caregiver_id),
    FOREIGN KEY (patient_id)   REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (caregiver_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- A patient grants a doctor permission to view their medication records.
CREATE TABLE doctor_links (
    patient_id INT NOT NULL,
    doctor_id  INT NOT NULL,
    PRIMARY KEY (patient_id, doctor_id),
    FOREIGN KEY (patient_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (doctor_id)  REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE medications (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    user_id         INT          NOT NULL,
    name            VARCHAR(255) NOT NULL,
    dose            VARCHAR(100) NOT NULL,              -- e.g. "10 mg"
    pills_per_dose  INT          NOT NULL DEFAULT 1,
    pills_remaining INT          NOT NULL DEFAULT 0,
    instructions    VARCHAR(500) NOT NULL DEFAULT '',   -- e.g. "Take with food"
    pill_photo      VARCHAR(255) NULL,                  -- file name in instance/pill_photos
    imprint         VARCHAR(50)  NOT NULL DEFAULT '',   -- letters/numbers stamped on the pill
    active          TINYINT      NOT NULL DEFAULT 1,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- One row per daily dose time ("08:00", "20:00", ...)
CREATE TABLE med_times (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    medication_id INT        NOT NULL,
    time_of_day   VARCHAR(5) NOT NULL,                  -- "HH:MM"
    UNIQUE (medication_id, time_of_day),
    FOREIGN KEY (medication_id) REFERENCES medications(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- One row per dose actually taken. The UNIQUE key prevents recording a dose twice.
CREATE TABLE dose_logs (
    id             INT AUTO_INCREMENT PRIMARY KEY,
    medication_id  INT         NOT NULL,
    scheduled_date VARCHAR(10) NOT NULL,                -- "YYYY-MM-DD"
    scheduled_time VARCHAR(5)  NOT NULL,                -- "HH:MM"
    taken_at       VARCHAR(19) NOT NULL,                -- "YYYY-MM-DDTHH:MM:SS"
    UNIQUE (medication_id, scheduled_date, scheduled_time),
    FOREIGN KEY (medication_id) REFERENCES medications(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE emergency_contacts (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    user_id      INT          NOT NULL,
    name         VARCHAR(255) NOT NULL,
    relationship VARCHAR(100) NOT NULL DEFAULT '',
    phone        VARCHAR(50)  NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS doctor_notes (
 id INT AUTO_INCREMENT PRIMARY KEY, patient_id INT NOT NULL, doctor_id INT NOT NULL,
 body TEXT NOT NULL, created_at VARCHAR(40) NOT NULL,
 FOREIGN KEY(patient_id) REFERENCES users(id), FOREIGN KEY(doctor_id) REFERENCES users(id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS doctor_reviews (
 patient_id INT NOT NULL, doctor_id INT NOT NULL, reviewed_at VARCHAR(40), follow_up VARCHAR(10),
 PRIMARY KEY(patient_id,doctor_id), FOREIGN KEY(patient_id) REFERENCES users(id), FOREIGN KEY(doctor_id) REFERENCES users(id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS conversations (
 id INT AUTO_INCREMENT PRIMARY KEY, patient_id INT NOT NULL, doctor_id INT NOT NULL,
 medication_id INT, subject VARCHAR(120) NOT NULL, created_at VARCHAR(40) NOT NULL,
 FOREIGN KEY(patient_id) REFERENCES users(id), FOREIGN KEY(doctor_id) REFERENCES users(id), FOREIGN KEY(medication_id) REFERENCES medications(id)
) ENGINE=InnoDB;
CREATE TABLE IF NOT EXISTS messages (
 id INT AUTO_INCREMENT PRIMARY KEY, conversation_id INT NOT NULL, sender_id INT NOT NULL,
 body TEXT NOT NULL, created_at VARCHAR(40) NOT NULL, read_at VARCHAR(40),
 FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
 FOREIGN KEY(sender_id) REFERENCES users(id), INDEX messages_conversation(conversation_id,id)
) ENGINE=InnoDB;
