"""One-time MySQL setup for PillPal.

    python setup_mysql.py

It asks for your MySQL root password (typed into your own terminal, never saved), then:
  1. creates a database called `pillpal`
  2. creates a MySQL login just for the app (user `pillpal`, random password), so the app
     never runs as root
  3. saves the connection details in .env as DATABASE_URL (.env is git-ignored)
  4. creates the tables (schema_mysql.sql) and, if you want, loads the demo data

After that, `python main.py` uses MySQL automatically. Delete or comment out DATABASE_URL in
.env to go back to the SQLite file. Safe to run again: it resets the app user's password and
asks before erasing any data.
"""

import getpass
import os
import re
import secrets
import sys
from urllib.parse import quote

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.join(BASE_DIR, ".env")
NAME_RE = re.compile(r"^[A-Za-z0-9_]+$")


def ask(prompt, default):
    value = input(f"{prompt} [{default}]: ").strip()
    return value or default


def write_env(database_url):
    """Set DATABASE_URL in .env, keeping any other settings already there."""
    lines = []
    if os.path.exists(ENV_PATH):
        with open(ENV_PATH, encoding="utf-8") as f:
            lines = [l.rstrip("\n") for l in f if not l.startswith("DATABASE_URL=")]
    lines.append(f"DATABASE_URL={database_url}")
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def create_database_and_user(host, port, root_user, root_password, db_name, app_user):
    import pymysql

    app_password = secrets.token_urlsafe(18)
    conn = pymysql.connect(host=host, port=port, user=root_user, password=root_password)
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4")
            # Two host names so the login works whether MySQL sees "localhost" or "127.0.0.1".
            for user_host in ("localhost", "127.0.0.1"):
                cur.execute("CREATE USER IF NOT EXISTS %s@%s IDENTIFIED BY %s", (app_user, user_host, app_password))
                cur.execute("ALTER USER %s@%s IDENTIFIED BY %s", (app_user, user_host, app_password))
                cur.execute(f"GRANT ALL PRIVILEGES ON `{db_name}`.* TO %s@%s", (app_user, user_host))
        conn.commit()
    finally:
        conn.close()
    return f"mysql://{quote(app_user)}:{quote(app_password)}@{host}:{port}/{db_name}"


def main():
    try:
        import pymysql
    except ImportError:
        sys.exit("PyMySQL isn't installed. Run:  pip install -r requirements.txt")

    print("PillPal MySQL setup (press Enter to accept the value in [brackets])\n")
    host = ask("MySQL host", "127.0.0.1")
    port = int(ask("MySQL port", "3306"))
    root_user = ask("Admin user", "root")
    root_password = getpass.getpass(f"Password for {root_user} (hidden as you type): ")
    db_name = ask("Database name for PillPal", "pillpal")
    app_user = ask("MySQL user for the app", "pillpal")
    if not (NAME_RE.match(db_name) and NAME_RE.match(app_user)):
        sys.exit("Use only letters, numbers and _ in the database and user names.")

    try:
        url = create_database_and_user(host, port, root_user, root_password, db_name, app_user)
    except pymysql.err.OperationalError as e:
        code = e.args[0] if e.args else None
        if code == 1045:
            sys.exit("MySQL said the admin password is wrong. Nothing was changed. Try again.")
        if code in (2003, 2013):
            sys.exit(f"Couldn't reach MySQL at {host}:{port}. Is the MySQL80 service running?")
        raise
    write_env(url)
    print(f"\n[ok] Database `{db_name}` and user `{app_user}` are ready.")
    print("[ok] Saved the connection settings in .env (git ignores this file).")

    # Use the new settings for the rest of this script.
    os.environ["DATABASE_URL"] = url
    import main as app_module
    app_module.app.config["DATABASE_URL"] = url

    answer = input("\nCreate the tables and load the demo data now? "
                   "This ERASES any PillPal data already in this database. [Y/n] ")
    if answer.strip().lower() in ("", "y", "yes"):
        import seed
        seed.seed()
        print("[ok] Tables created and demo data loaded.")
    else:
        print("Skipped. Later, run  python seed.py  (demo data) or  flask --app main init-db  (empty tables).")

    print("\nDone! Start PillPal with:  python main.py")
    print(f"You can also browse the data in MySQL Workbench: database `{db_name}`.")


if __name__ == "__main__":
    main()
