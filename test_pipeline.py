import csv
import json
import os
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bing_etl import model, warehouse

SOURCE = Path(__file__).resolve().parents[1] / "data/BING_MultiDays.csv"


class PipelineTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raw = Path(tmp.name) / "input.csv"
        self.db = str(self.raw.with_suffix(".db"))
        settings = patch.dict(os.environ, BING_SQLITE=self.db)
        settings.start()
        self.addCleanup(settings.stop)
        with SOURCE.open(encoding="utf-8-sig", newline="") as src:
            reader = csv.reader(src)
            self.header, self.row = next(reader), next(reader)

    def write(self, *rows):
        with self.raw.open("w", newline="") as out:
            csv.writer(out).writerows([self.header, *rows])

    def test_invalid_values(self):
        for field, bad in [("Date", "2/30/2026"), ("Spend", "-1"),
                           ("Spend", "1.002"), ("Ad ID", "[1"), ("Clicks", "1.2"),
                           ("Avg. position", ""), ("Account number", "")]:
            with self.subTest(field=field):
                values = self.row.copy()
                values[self.header.index(field)] = bad
                with self.assertRaises(ValueError):
                    model.normalize(values)

    def test_duplicate_with_different_metrics(self):
        self.write(self.row, self.row[:-1] + ["123"])
        with self.assertRaisesRegex(ValueError, "duplicate grain"):
            model.validate(self.raw)

    def test_empty_or_truncated(self):
        for rows in [[], [self.row[:-1]]]:
            self.write(*rows)
            with self.assertRaises(ValueError):
                model.validate(self.raw)

    def test_unexpected_header(self):
        self.header.reverse()
        self.write(self.row)
        with self.assertRaisesRegex(ValueError, "header"):
            model.validate(self.raw)

    def test_rollback(self):
        self.write(self.row)
        clean = model.validate(self.raw)
        star = Path(model.transform(clean))
        warehouse.publish(star, clean)
        data = json.loads(star.read_text())
        data[model.FACT][0][model.COLUMNS[model.FACT].index("clicks")] = 99
        star.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "daily totals"):
            warehouse.publish(star, clean)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT clicks FROM fact_ad_performance").fetchall(), [(0,)])

    def test_full_snapshot_twice(self):
        self.raw.write_bytes(SOURCE.read_bytes())
        for _ in range(2):
            clean = model.validate(self.raw)
            self.assertEqual(warehouse.publish(model.transform(clean), clean), 12497)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(db.execute("""SELECT COUNT(*), SUM(impressions), SUM(clicks),
                SUM(spend_cents), SUM(conversions), SUM(assists)
                FROM fact_ad_performance""").fetchone(), (12497, 63997, 2149, 185316, 8, 7))
            self.assertEqual(db.execute("""SELECT impressions, conversions FROM fact_ad_performance
                WHERE avg_position IS NULL""").fetchall(), [(0, 1)])
            self.assertEqual(db.execute("""SELECT COUNT(*), SUM(conversions), ROUND(SUM(spend),2)
                FROM v_campaign_daily""").fetchone(), (352, 8, 1853.16))
