"""Database connections for PillPal: MySQL or SQLite, behind one small interface.

Which database is used:
    * DATABASE_URL set (e.g. in .env) to   mysql://user:password@127.0.0.1:3306/pillpal  -> MySQL
    * otherwise                                                                        -> SQLite file

The rest of the app writes SQL once, SQLite-style (`?` placeholders, `INSERT OR IGNORE`).
For MySQL, `_to_mysql()` converts those few differences, so every query runs on both.
Rows work the same way on both databases: row["name"] and row[0].
"""

import os
import re
import sqlite3
from urllib.parse import unquote, urlsplit

try:
    import pymysql
    import pymysql.cursors
    MYSQL_ERRORS = (pymysql.err.IntegrityError,)
except ImportError:  # MySQL support is optional; SQLite always works
    pymysql = None
    MYSQL_ERRORS = ()

# Catch this instead of sqlite3.IntegrityError so the code works on both databases.
IntegrityError = (sqlite3.IntegrityError,) + MYSQL_ERRORS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def is_mysql(url):
    return bool(url) and url.startswith("mysql")


def parse_mysql_url(url):
    parts = urlsplit(url)
    return {
        "host": parts.hostname or "127.0.0.1",
        "port": parts.port or 3306,
        "user": unquote(parts.username or ""),
        "password": unquote(parts.password or ""),
        "database": parts.path.lstrip("/"),
    }


def connect(sqlite_path, mysql_url=None):
    """Open a connection to MySQL (if mysql_url is set) or the SQLite file."""
    if is_mysql(mysql_url):
        if pymysql is None:
            raise RuntimeError("DATABASE_URL points to MySQL but PyMySQL isn't installed. "
                               "Run: pip install -r requirements.txt")
        return MySQLConnection(parse_mysql_url(mysql_url))
    os.makedirs(os.path.dirname(sqlite_path) or ".", exist_ok=True)
    conn = sqlite3.connect(sqlite_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def schema_path(mysql_url=None):
    return os.path.join(BASE_DIR, "schema_mysql.sql" if is_mysql(mysql_url) else "schema.sql")


# Columns added after the first release. Databases created earlier get them on startup,
# so nobody has to erase their data. (table, column, SQLite type, MySQL type)
ADDED_COLUMNS = [
    ("medications", "pill_photo", "TEXT", "VARCHAR(255) NULL"),
    ("medications", "imprint", "TEXT NOT NULL DEFAULT ''", "VARCHAR(50) NOT NULL DEFAULT ''"),
]


def table_columns(conn, table):
    """Column names of a table, or None if the table doesn't exist yet."""
    if isinstance(conn, MySQLConnection):
        exists = conn.execute(
            "SELECT 1 FROM information_schema.tables WHERE table_schema = DATABASE() AND table_name = ?",
            (table,)).fetchone()
        if exists is None:
            return None
        return {r["Field"] for r in conn.execute(f"SHOW COLUMNS FROM {table}")}
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {r["name"] for r in rows} or None


def add_missing_columns(conn):
    """Bring an older database up to date. Returns the columns that were added."""
    added = []
    mysql = isinstance(conn, MySQLConnection)
    for table, column, sqlite_type, mysql_type in ADDED_COLUMNS:
        existing = table_columns(conn, table)
        if existing is None or column in existing:
            continue
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {mysql_type if mysql else sqlite_type}")
        added.append(f"{table}.{column}")
    conn.commit()
    return added


# ------------------------------------------------------------------ MySQL

def _to_mysql(sql):
    sql = sql.replace("%", "%%")                     # PyMySQL uses % for parameters
    sql = sql.replace("?", "%s")
    sql = re.sub(r"\bINSERT\s+OR\s+IGNORE\b", "INSERT IGNORE", sql, flags=re.IGNORECASE)
    return sql


class Row(dict):
    """A dict that also allows row[0], like sqlite3.Row."""

    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


class Cursor:
    def __init__(self, cursor):
        self._cursor = cursor

    @property
    def lastrowid(self):
        return self._cursor.lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def fetchone(self):
        row = self._cursor.fetchone()
        return Row(row) if row is not None else None

    def fetchall(self):
        return [Row(r) for r in self._cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())


class MySQLConnection:
    def __init__(self, settings):
        self._conn = pymysql.connect(
            host=settings["host"], port=settings["port"], user=settings["user"],
            password=settings["password"], database=settings["database"],
            charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor, autocommit=False,
        )

    def execute(self, sql, params=()):
        cur = self._conn.cursor()
        cur.execute(_to_mysql(sql), tuple(params) or None)
        return Cursor(cur)

    def executemany(self, sql, seq_of_params):
        cur = self._conn.cursor()
        cur.executemany(_to_mysql(sql), [tuple(p) for p in seq_of_params])
        return Cursor(cur)

    def executescript(self, script):
        """Run a .sql file: statements separated by ';' at the end of a line."""
        script = "\n".join(line for line in script.splitlines() if not line.strip().startswith("--"))
        cur = self._conn.cursor()
        for statement in re.split(r";\s*\n", script):
            if statement.strip():
                cur.execute(statement)          # schema files have no parameters
        self._conn.commit()

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()
