"""Non-destructive upgrade for existing PillPal databases. Run once before startup."""
import sqlite3
from main import app, init_db
import os


def migrate():
    from main import using_mysql, connect_db
    from pathlib import Path
    if using_mysql():
        db = connect_db()
        try:
            db.executescript(Path(__file__).with_name('doctor_workflow_mysql.sql').read_text())
        finally:
            db.close()
        return
    path = app.config['DATABASE']
    if not os.path.exists(path):
        init_db()
        return
    db = sqlite3.connect(path)
    try:
        sql = db.execute("SELECT sql FROM sqlite_master WHERE name='users'").fetchone()[0]
        if "'doctor'" not in sql:
            # Back up before rebuilding the role constraint. All IDs remain unchanged.
            backup = sqlite3.connect(path + '.before-doctors.bak')
            db.backup(backup)
            backup.close()
            db.execute('PRAGMA foreign_keys=OFF')
            db.execute('BEGIN IMMEDIATE')
            db.execute(sql.replace('CREATE TABLE users', 'CREATE TABLE users_upgrade', 1).replace("'caregiver'", "'caregiver', 'doctor'"))
            db.execute('INSERT INTO users_upgrade SELECT * FROM users')
            db.execute('DROP TABLE users')
            db.execute('ALTER TABLE users_upgrade RENAME TO users')
        db.execute('CREATE TABLE IF NOT EXISTS doctor_links (patient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, doctor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, PRIMARY KEY(patient_id, doctor_id))')
        if db.execute('PRAGMA foreign_key_check').fetchall():
            raise RuntimeError('Foreign key check failed')
        from pathlib import Path
        for statement in Path(__file__).with_name('doctor_workflow.sql').read_text().split(';'):
            if statement.strip():
                db.execute(statement)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == '__main__':
    migrate()
    print('Doctor accounts migration completed; existing records preserved.')
