"""Import daily energy reports without synthesizing live power samples."""
import csv
import logging
import math
import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path


class DailyCsv:
    def __init__(self, config):
        settings = config.config_data.get("daily_csv", {})
        self.folder = Path(settings.get("folder", "data/import"))
        self.delimiter = settings.get("delimiter", ";")
        self.decimal = settings.get("decimal", ".")
        self.date_format = settings.get("date_format", "%Y-%m-%d")
        names = settings.get("columns", {})
        self.fields = [names.get(key, key) for key in
                       ("date", "production", "consumption", "feed_in")]
        if len(set(self.fields)) != 4 or self.decimal not in (".", ","):
            raise ValueError("Check daily_csv column names and decimal separator")
        self.last_import = None

    def energy(self, raw):
        value = float(raw.strip().replace(self.decimal, "."))
        if not math.isfinite(value) or value < 0:
            raise ValueError("Expected non-negative finite kWh")
        return value

    def read_file(self, path):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = csv.DictReader(stream, delimiter=self.delimiter, strict=True)
            if any((rows.fieldnames or []).count(key) != 1 for key in self.fields):
                raise ValueError(f"{path}: missing or ambiguous columns")
            for row in rows:
                try:
                    if None in row or None in row.values():
                        raise ValueError("Incorrect number of columns")
                    stamp, *values = [row[key].strip() for key in self.fields]
                    day = datetime.strptime(stamp, self.date_format).date()
                    if day > date.today():
                        raise ValueError("Future date")
                    yield day.isoformat(), tuple(map(self.energy, values))
                except ValueError as error:
                    raise ValueError(f"{path}:{rows.line_num}: {error}") from error

    def import_history(self, database):
        files = sorted(self.folder.glob("*.csv"))
        signature = [(p, p.stat().st_mtime_ns, p.stat().st_size) for p in files]
        if signature == self.last_import:
            return
        pending = {}
        for path in files:
            for day, values in self.read_file(path):
                if pending.setdefault(day, values) != values:
                    raise ValueError(f"{path}: conflicting totals for {day}")
        if pending:
            with closing(sqlite3.connect(database)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                self.store(db, pending)
        self.last_import = signature

    @staticmethod
    def store(db, pending):
        if db.execute("SELECT 1 FROM current LIMIT 1").fetchone():
            raise ValueError("DailyCsv requires a separate database from live devices")
        existing = {str(day): (p, c, f) for day, p, c, f in db.execute(
            "SELECT date, produced_b, consumed_b, fed_in_b FROM days")}
        db.execute("CREATE TABLE IF NOT EXISTS daily_csv (date STRING PRIMARY KEY)")
        imported = {row[0] for row in db.execute("SELECT date FROM daily_csv")}
        if existing.keys() != imported:
            raise ValueError("Refusing to mix CSV and existing history")
        added = 0
        for day, values in sorted(pending.items()):
            if day in existing:
                if existing[day] != values:
                    raise ValueError(f"Conflicting stored totals for {day}")
                continue
            db.execute("INSERT INTO days VALUES (?,0,?,0,?,0,?)", (day, *values))
            db.execute("INSERT INTO daily_csv VALUES (?)", (day,))
            added += 1
        if not added:
            return
        for table, key in (("months", "substr(date,1,7)"),
                           ("years", "substr(date,1,4)"), ("all_time", "'all_time'")):
            db.execute(f"INSERT OR REPLACE INTO {table} "
                       f"SELECT {key},0,sum(produced_b),0,sum(consumed_b),0,sum(fed_in_b) "
                       f"FROM days GROUP BY {key} ORDER BY 1")
        logging.info("DailyCsv: imported %d new days", added)
