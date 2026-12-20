import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from devices.DailyCsv import DailyCsv


class CsvTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        self.report = folder / "test.csv"
        self.target = folder / "db.sqlite"
        self.options = {"folder": folder}
        self.config = SimpleNamespace(config_data={"daily_csv": self.options})
        self.db = sqlite3.connect(self.target)
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE current(date STRING)")
        for table in ("days", "months", "years", "all_time"):
            self.db.execute(f"CREATE TABLE {table}(date STRING PRIMARY KEY, "
                            "produced_a REAL, produced_b REAL, consumed_a REAL, "
                            "consumed_b REAL, fed_in_a REAL, fed_in_b REAL)")

    def load(self, data):
        self.report.write_text("date;production;consumption;feed_in\n" + data, encoding="utf-8")
        DailyCsv(self.config).import_history(self.target)

    def test_overlap_and_rollups(self):
        self.load("2024-01-01;1;2;3\n")
        self.load("2023-12-31;4;5;6\n2024-01-01;1;2;3\n2024-01-02;2;3;4\n")
        for table in ("years", "months", "all_time"):
            rows = self.db.execute(f"SELECT produced_b, consumed_b, fed_in_b FROM {table} ORDER BY date")
            self.assertEqual(rows.fetchall(), [(7, 10, 13)] if table == "all_time" else [(4, 5, 6), (3, 5, 7)])

    def test_conflict_rolls_back(self):
        self.load("2024-01-02;4;5;6")
        with self.assertRaises(ValueError):
            self.load("2024-01-01;1;2;3\n2024-01-02;8;5;6")
        self.assertEqual(self.db.execute("SELECT date FROM days").fetchall(), [("2024-01-02",)])

    def test_invalid_rows(self):
        for row in ("2024-02-30;1;2;3", "2024-01-01;nan;2;3", "2024-01-01;-1;2;3",
                    "2024-01-01;1;2", "2024-01-01;1;2;3\n2024-01-01;2;3;4"):
            with self.assertRaises(ValueError):
                self.load(row)

    def test_live_database(self):
        self.db.execute("INSERT INTO current VALUES ('cur')")
        self.db.commit()
        with self.assertRaises(ValueError):
            self.load("2024-01-01;1;2;3")

    def test_mapped_columns(self):
        self.options.update(decimal=",", date_format="%d/%m/%Y", columns={"production": "PV"})
        self.report.write_text("date;consumption;PV;feed_in\n29/02/2024;2;1,5;0", encoding="utf-8-sig")
        DailyCsv(self.config).import_history(self.target)
        self.assertEqual(self.db.execute("SELECT date, produced_b FROM days").fetchone(), ("2024-02-29", 1.5))
