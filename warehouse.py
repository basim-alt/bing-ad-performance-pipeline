"""Create the schema, then publish and reconcile the snapshot in one transaction."""
import json
import os
from collections import Counter
from contextlib import closing
from pathlib import Path

from bing_etl.model import COLUMNS, FACT


def connect():
    if os.getenv("BING_SQLITE"):
        import sqlite3
        db = sqlite3.connect(os.environ["BING_SQLITE"])
        db.execute("PRAGMA foreign_keys=ON")
        return db
    import pymysql
    return pymysql.connect(host=os.environ["MYSQL_HOST"], user=os.environ["MYSQL_USER"],
                           password=os.environ["MYSQL_PASSWORD"],
                           database=os.environ["MYSQL_DATABASE"], charset="utf8mb4")


def reconcile(cur, validated):
    expected = {}
    metrics = ("impressions", "clicks", "spend_cents", "conversions", "assists")
    with open(validated) as src:
        for line in src:
            r = json.loads(line)
            group = expected.setdefault((r["report_date"], r["currency_code"]), Counter())
            group.update({m: r[m] for m in metrics})
            group["rows"] += 1
    cur.execute("""SELECT d.report_date, currency_code, COUNT(*), SUM(impressions),
                          SUM(clicks), SUM(spend_cents), SUM(conversions), SUM(assists)
                   FROM fact_ad_performance f JOIN dim_date d ON f.date_key=d.date_key
                   GROUP BY d.report_date, currency_code""")
    actual = {(str(day), currency): dict(zip(("rows", *metrics), totals))
              for day, currency, *totals in cur.fetchall()}
    if not expected or actual != expected:
        raise ValueError("daily totals differ from validated input")


def publish(snapshot, validated):
    tables = json.loads(Path(snapshot).read_text())
    sqlite = bool(os.getenv("BING_SQLITE"))
    parameter = "?" if sqlite else "%s"
    with closing(connect()) as db, closing(db.cursor()) as cur:
        schema = Path(__file__).with_name("schema.sql").read_text()
        for sql in schema.split(";"):
            if sql.strip():
                if not sqlite:
                    sql = sql.replace("CREATE VIEW IF NOT EXISTS", "CREATE OR REPLACE VIEW")
                cur.execute(sql)
        db.commit()  # DDL is separate because MySQL implicitly commits it.
        try:
            cur.execute("BEGIN")
            for name in reversed(COLUMNS):
                cur.execute(f"DELETE FROM {name}")
            for name, fields in COLUMNS.items():
                params = ", ".join([parameter] * len(fields))
                insert = f"INSERT INTO {name} ({', '.join(fields)}) VALUES ({params})"
                cur.executemany(insert, tables[name])
            reconcile(cur, validated)
            db.commit()
        except Exception:
            db.rollback()
            raise
    return len(tables[FACT])
