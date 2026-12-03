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
