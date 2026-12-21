import json
import os
import tempfile
import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch

import config
import grabber
import server
from devices.Dummy import Dummy


class Clock(datetime):
    """Simulate a UTC host independently of the machine running the test."""
    instant = None

    @classmethod
    def now(cls, tz=None):
        if tz is None:
            return cls.instant.replace(tzinfo=None)
        return cls.instant.astimezone(tz)

    @classmethod
    def today(cls):
        return cls.now()


class DashboardTimezoneTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        os.mkdir("data")
        grabber.create_new_db()
        self.device = Dummy(None)
        self.cfg = config.Config.__new__(config.Config)
        self.cfg.config_data = {
            "logging": "normal", "grabber": {"interval_s": 5},
            "prices": {"price_per_grid_kwh": 0.3, "revenue_per_fed_in_kwh": 0.1},
            "device": {"start_date": date(2024, 12, 30)},
        }
        for module, name, value in ((server, "config", self.cfg), (grabber, "config", self.cfg),
                                    (grabber, "real_time_seconds_counter", 0), (config, "datetime", Clock)):
            replacement = patch.object(module, name, value)
            replacement.start()
            self.addCleanup(replacement.stop)

    def set_clock(self, stamp, zone):
        Clock.instant = datetime.fromisoformat(stamp).replace(tzinfo=timezone.utc)
        self.cfg.config_data["time_zone"] = zone
        self.cfg.load_settings(self.cfg.config_data)

    def test_dashboard_east_of_utc(self):
        self.set_clock("2024-12-31T23:15", "Europe/Berlin")
        grabber.update_data(self.device)
        self.assertEqual(json.loads(server.get_json_data_current())["state"], "ok")
        self.assertEqual(json.loads(server.get_json_data_dates())["year_max"], 2025)
        self.assertEqual(json.loads(server.get_json_data_statistics())["days_of_operation"], 2)
        self.assert_day("2025-01-01", "00:15")

    def test_dashboard_west_of_utc(self):
        self.set_clock("2025-01-01T05:15", "America/Los_Angeles")
        grabber.update_data(self.device)
        self.assertEqual(json.loads(server.get_json_data_current())["state"], "ok")
        self.assertEqual(json.loads(server.get_json_data_dates())["year_max"], 2024)
        self.assert_day("2024-12-31", "21:15")

    def assert_day(self, day, minute):
        db = server.Database("data/db.sqlite")
        self.assertEqual(db.execute("SELECT date FROM days"), [(day,)])
        self.assertEqual(db.execute("SELECT time FROM real_time ORDER BY ID DESC LIMIT 1"), [(minute,)])

    def test_midnight_before_first_sample(self):
        self.set_clock("2025-03-29T22:59", "Europe/Berlin")
        self.assertEqual(json.loads(server.get_json_data_current())["state"], "nodata")
        grabber.update_data(self.device)
        self.set_clock("2025-03-29T23:00", "Europe/Berlin")
        self.assertEqual(json.loads(server.get_json_data_current())["state"], "nodata")
        grabber.update_data(self.device)
        self.assertEqual(json.loads(server.get_json_data_current())["today_produced_kwh"], 0)

    def test_dst_transitions(self):
        for stamp, expected in (("2025-03-30T00:59", "01:59 +0100"),
                                ("2025-03-30T01:00", "03:00 +0200"),
                                ("2025-10-26T00:59", "02:59 +0200"),
                                ("2025-10-26T01:00", "02:00 +0100")):
            self.set_clock(stamp, "Europe/Berlin")
            self.assertEqual(self.cfg.now().strftime("%H:%M %z"), expected)

    def test_first_day_statistics(self):
        self.set_clock("2024-12-29T23:15", "Europe/Berlin")
        grabber.update_data(self.device)
        stats = json.loads(server.get_json_data_statistics())
        self.assertEqual(stats["days_of_operation"], 0)
        self.assertGreaterEqual(stats["average_daily_production_kwh"], 0)

    def test_unset_timezone_uses_host_clock(self):
        self.set_clock("2025-01-01T00:15", None)
        self.assertEqual(self.cfg.now(), datetime(2025, 1, 1, 0, 15))
