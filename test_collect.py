import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import collect

START = datetime(2026, 12, 28, 14, 7, tzinfo=timezone.utc)


def replay(day):
    """Each station's price at every time, the way the app reads them."""
    return {
        (station, fuel): [
            next((price for at, price in reversed(changes) if at <= i), None)
            for i in range(len(day["times"]))
        ]
        for station, fuels in day["stations"].items()
        for fuel, changes in fuels.items()
    }


class CollectTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "data"

    def save(self, after, stations):
        return collect.save(self.folder, START + after, stations)

    def day(self, name="2026-12-28"):
        return json.loads((self.folder / f"{name}.json").read_text("utf-8"))

    def test_only_writes_changes(self):
        hour = timedelta(hours=1)
        self.save(0 * hour, {"é|1": {"regular": 1549}})
        self.save(1 * hour, {"é|1": {"regular": 1549}, "b|2": {"diesel": 2000}})
        self.save(2 * hour, {"é|1": {"regular": 1519}})
        day = self.day()
        self.assertEqual(day["stations"]["é|1"], {"regular": [[0, 1549], [2, 1519]]})
        self.assertEqual(
            replay(day),
            {
                ("é|1", "regular"): [1549, 1549, 1519],
                ("b|2", "diesel"): [None, 2000, None],
            },
        )

    def test_one_reading_an_hour(self):
        self.assertTrue(self.save(timedelta(), {"a|1": {"regular": 1549}}))
        self.assertFalse(self.save(timedelta(minutes=30), {"a|1": {"regular": 1}}))
        self.assertFalse(self.save(timedelta(minutes=-30), {"a|1": {"regular": 1}}))
        self.assertTrue(self.save(timedelta(minutes=53), {"a|1": {"regular": 1549}}))
        self.assertEqual(len(self.day()["times"]), 2)

    def test_days_follow_quebec_time_and_old_ones_go(self):
        for days in range(400):
            self.save(timedelta(days=days), {"a|1": {"regular": 1549}})
        index = json.loads((self.folder / "index.json").read_text())
        self.assertEqual(len(index["days"]), 365)
        self.assertEqual(max(index["days"]), "2028-01-31")
        self.assertEqual(len(list(self.folder.glob("20*.json"))), 365)
        # 9 p.m. in Quebec is already the next day in UTC.
        late = datetime(2028, 2, 2, 2, 0, tzinfo=timezone.utc)
        collect.save(self.folder, late, {"a|1": {"regular": 1549}})
        self.assertEqual(self.day("2028-02-01")["times"], [int(late.timestamp())])

    def test_the_index_can_be_rebuilt(self):
        self.save(timedelta(), {"a|1": {"regular": 1549}})
        self.save(timedelta(hours=1), {"a|1": {"regular": 1549}})
        (self.folder / "index.json").unlink()
        self.save(timedelta(days=1), {"a|1": {"regular": 1549}})
        index = json.loads((self.folder / "index.json").read_text())
        self.assertEqual(index["days"], {"2026-12-28": 2, "2026-12-29": 1})

    def test_reads_the_feed(self):
        feature = {
            "properties": {
                "Address": " 1 rue Test, Montréal ",
                "PostalCode": "H0H 0H0",
                "Prices": [
                    {"GasType": "Régulier", "Price": "154,9¢", "IsAvailable": True},
                    {"GasType": "Super", "Price": "170.9¢", "IsAvailable": False},
                    {"GasType": "Diesel", "Price": None, "IsAvailable": True},
                ],
            }
        }
        feed = {
            "metadata": {"generated_at": "2026-12-28T20:40:00.2287726Z"},
            "features": [feature],
        }
        with self.assertRaises(ValueError):
            collect.read_feed(feed)
        collect.MIN_STATIONS, before = 1, collect.MIN_STATIONS
        self.addCleanup(setattr, collect, "MIN_STATIONS", before)
        read_at, stations = collect.read_feed(feed)
        self.assertEqual(read_at, datetime(2026, 12, 28, 20, 40, tzinfo=timezone.utc))
        self.assertEqual(stations, {"1 rue Test, Montréal|H0H 0H0": {"regular": 1549}})


if __name__ == "__main__":
    unittest.main()
