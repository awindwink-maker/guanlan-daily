from datetime import date
from pathlib import Path
import sqlite3
import tempfile
import unittest

from archive import bounds, connect, local_day


class Baseline(unittest.TestCase):
    def test_dates(self):
        self.assertEqual(local_day(16*3600), date(1970,1,2))
        self.assertEqual(bounds('week', date(2027,1,1)), (date(2026,12,28),date(2027,1,4)))
        self.assertEqual(bounds('month', date(2024,2,29)), (date(2024,2,1),date(2024,3,1)))
        self.assertEqual(bounds('month', date(2026,12,29))[1], date(2027,1,1))
        with self.assertRaises(ValueError):
            bounds('year', date.today())

    def test_storage(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / '测试 资料.db'
            with connect(db, create=True) as con:
                self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            with connect(db) as con:
                self.assertEqual(con.execute("SELECT count(*) FROM revision").fetchone()[0],0)

    def test_foreign_file(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / 'other.db'
            c = sqlite3.connect(db)
            c.execute('CREATE TABLE x (v TEXT)')
            c.close()
            before = db.read_bytes()
            with self.assertRaises(RuntimeError), connect(db, create=True):
                self.fail()
            self.assertEqual(db.read_bytes(), before)
