"""观澜的本地档案。批次提交后，旧版本仍能按批次 ID 查询。"""
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "daybook.sqlite3"
CST = timezone(timedelta(hours=8))
APP_ID, VERSION = 0x44415942, 1
TOPICS = ("AI", "电商", "政治", "科技", "经济")
AREAS = ("国内", "国际")
SCHEMA = """
CREATE TABLE batch (
    id INTEGER PRIMARY KEY, started INTEGER NOT NULL, finished INTEGER NOT NULL,
    added INTEGER NOT NULL, revised INTEGER NOT NULL
);
CREATE TABLE receipt (
    batch INTEGER REFERENCES batch(id), source TEXT NOT NULL, outcome TEXT NOT NULL,
    detail TEXT NOT NULL, total INTEGER NOT NULL, latest INTEGER,
    PRIMARY KEY(batch,source)
);
CREATE TABLE article (
    id INTEGER PRIMARY KEY, url TEXT NOT NULL UNIQUE, source TEXT NOT NULL,
    first_batch INTEGER NOT NULL REFERENCES batch(id)
);
CREATE TABLE revision (
    article INTEGER NOT NULL REFERENCES article(id), batch INTEGER NOT NULL REFERENCES batch(id),
    published INTEGER NOT NULL, day TEXT NOT NULL, title TEXT NOT NULL, summary TEXT NOT NULL,
    topics TEXT NOT NULL, area TEXT NOT NULL, signature TEXT NOT NULL,
    PRIMARY KEY(article,batch)
);
CREATE INDEX idx_period ON revision(day,published);
CREATE TABLE bookmark (
    article INTEGER PRIMARY KEY REFERENCES article(id), saved INTEGER NOT NULL
);
"""


def local_day(stamp):
    return datetime.fromtimestamp(stamp, CST).date()


def bounds(mode, anchor):
    """Inclusive start and exclusive end, in China Standard Time."""
    if mode == "day":
        return anchor, anchor + timedelta(days=1)
    if mode == "week":
        first = anchor - timedelta(days=anchor.weekday())
        return first, first + timedelta(days=7)
    if mode == "month":
        first = anchor.replace(day=1)
        return first, (first + timedelta(days=32)).replace(day=1)
    if mode == "archive":
        return date(1970, 1, 1), date(9999, 12, 31)
    raise ValueError("未知周期")


@contextmanager
def connect(path=DB, *, create=False):
    path = Path(path).resolve()
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path.as_uri() + ("?mode=rwc" if create else "?mode=rw"),
                          uri=True, timeout=8)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA trusted_schema=OFF")
        if create:
            con.execute("BEGIN IMMEDIATE")
        identity = tuple(con.execute("PRAGMA " + p).fetchone()[0]
                         for p in ("application_id", "user_version"))
        if (create and identity == (0, 0)
                and not con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()):
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    con.execute(statement)
            con.execute(f"PRAGMA application_id={APP_ID}")
            con.execute(f"PRAGMA user_version={VERSION}")
            identity = APP_ID, VERSION
        if identity != (APP_ID, VERSION):
            raise RuntimeError("档案标识或版本不匹配，未写入。请核对数据文件。")
        if create:
            con.commit()
        yield con
    finally:
        con.close()
