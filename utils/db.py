import os
import re
import sqlite3
import time
from datetime import date, datetime, timezone


def _adapt_datetime(value):
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc).replace(tzinfo=None)
    return value.isoformat(sep=" ")


def _convert_datetime(raw):
    text = raw.decode()
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return text


sqlite3.register_adapter(datetime, _adapt_datetime)
sqlite3.register_adapter(date, lambda d: d.isoformat())
sqlite3.register_converter("DATETIME", _convert_datetime)
sqlite3.register_converter("TIMESTAMP", _convert_datetime)
sqlite3.register_converter("DATE", lambda raw: date.fromisoformat(raw.decode()))

_CHARSET = re.compile(
    r"(DEFAULT\s+)?(CHARACTER\s+SET|CHARSET)\s*=?\s*\w+(\s+COLLATE\s*=?\s*\w+)?|COLLATE\s*=?\s*\w+",
    re.IGNORECASE,
)
_AUTO_PK = re.compile(r"\bINT(EGER)?\s+AUTO_INCREMENT\s+PRIMARY\s+KEY", re.IGNORECASE)
_ENUM = re.compile(r"\bENUM\s*\([^)]*\)", re.IGNORECASE)
_UPSERT = re.compile(r"ON\s+DUPLICATE\s+KEY\s+UPDATE", re.IGNORECASE)
_VALUES_FN = re.compile(r"VALUES\s*\(\s*(\w+)\s*\)", re.IGNORECASE)
_IF_FN = re.compile(r"\bIF\s*\(", re.IGNORECASE)


def to_sqlite(sql):
    sql = sql.replace("%s", "?")
    sql = _CHARSET.sub("", sql)
    sql = _AUTO_PK.sub("INTEGER PRIMARY KEY AUTOINCREMENT", sql)
    sql = _ENUM.sub("TEXT", sql)
    sql = re.sub(r"\bNOW\(\)", "CURRENT_TIMESTAMP", sql, flags=re.IGNORECASE)
    match = _UPSERT.search(sql)
    if match:
        head, tail = sql[: match.start()], sql[match.end():]
        tail = _VALUES_FN.sub(lambda m: f"excluded.{m.group(1)}", tail)
        sql = f"{head}ON CONFLICT DO UPDATE SET{tail}"
    sql = _IF_FN.sub("IIF(", sql)
    return sql.rstrip().rstrip(";")


class Cursor:
    def __init__(self, database, dictionary=False):
        self._database = database
        self._dictionary = dictionary
        self._cursor = None

    def _raw(self):
        if self._cursor is None:
            self._cursor = self._database._new_cursor(self._dictionary)
        return self._cursor

    def execute(self, sql, params=()):
        self._database._before_query()
        if self._database.dialect == "sqlite":
            sql = to_sqlite(sql)
        try:
            self._raw().execute(sql, tuple(params) if params else ())
        except Exception as exc:
            if self._database._is_disconnect(exc) and self._database._reconnect():
                self._cursor = None
                self._raw().execute(sql, tuple(params) if params else ())
            else:
                raise
        return self

    def fetchone(self):
        row = self._raw().fetchone()
        return dict(row) if self._dictionary and row is not None and not isinstance(row, dict) else row

    def fetchall(self):
        rows = self._raw().fetchall()
        if self._dictionary:
            return [dict(r) if not isinstance(r, dict) else r for r in rows]
        return rows

    @property
    def lastrowid(self):
        return self._raw().lastrowid

    @property
    def rowcount(self):
        return self._raw().rowcount

    def close(self):
        if self._cursor is not None:
            self._cursor.close()
            self._cursor = None


class Database:
    """Thin wrapper so the bot runs on MySQL in production and SQLite locally."""

    def __init__(self, mysql_config=None, sqlite_path=None):
        self._last_used = time.monotonic()
        if mysql_config:
            import mysql.connector

            self.dialect = "mysql"
            self._mysql = mysql.connector
            self._config = dict(mysql_config, charset="utf8mb4", autocommit=False)
            self._conn = mysql.connector.connect(**self._config)
        else:
            self.dialect = "sqlite"
            path = sqlite_path or "data/bunbot.db"
            if path != ":memory:":
                os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            self._conn = sqlite3.connect(path, detect_types=sqlite3.PARSE_DECLTYPES)
            self._conn.execute("PRAGMA foreign_keys = ON")
            if path != ":memory:":
                self._conn.execute("PRAGMA journal_mode = WAL")

    @classmethod
    def from_env(cls):
        host = os.getenv("MYSQL_HOST")
        if host:
            config = {
                "host": host,
                "user": os.getenv("MYSQL_USER"),
                "password": os.getenv("MYSQL_PASSWORD"),
                "database": os.getenv("MYSQL_DB"),
            }
            port = os.getenv("MYSQL_PORT")
            if port:
                config["port"] = int(port)
            return cls(mysql_config=config)
        return cls(sqlite_path=os.getenv("DATABASE_PATH", "data/bunbot.db"))

    def _new_cursor(self, dictionary):
        if self.dialect == "mysql":
            return self._conn.cursor(dictionary=dictionary, buffered=True)
        cursor = self._conn.cursor()
        if dictionary:
            cursor.row_factory = sqlite3.Row
        return cursor

    def _before_query(self):
        now = time.monotonic()
        if self.dialect == "mysql" and now - self._last_used > 60:
            try:
                self._conn.ping(reconnect=True, attempts=3, delay=1)
            except Exception:
                self._reconnect()
        self._last_used = now

    def _is_disconnect(self, exc):
        if self.dialect != "mysql":
            return False
        errors = self._mysql.errors
        return isinstance(exc, (errors.OperationalError, errors.InterfaceError))

    def _reconnect(self):
        try:
            self._conn.close()
        except Exception:
            pass
        try:
            self._conn = self._mysql.connect(**self._config)
            return True
        except Exception:
            return False

    def cursor(self, dictionary=False, **_):
        return Cursor(self, dictionary=dictionary)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()

    def column_exists(self, table, column):
        cur = self.cursor()
        if self.dialect == "sqlite":
            cur.execute(f"PRAGMA table_info({table})")
            return any(row[1] == column for row in cur.fetchall())
        cur.execute(
            "SELECT COUNT(*) FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = %s AND column_name = %s",
            (table, column),
        )
        return cur.fetchone()[0] > 0

    def add_column(self, table, column, definition):
        if not self.column_exists(table, column):
            self.cursor().execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            self.commit()
