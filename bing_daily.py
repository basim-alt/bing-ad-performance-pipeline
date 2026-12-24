"""Manual snapshot DAG for a single host with shared task storage."""
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import mkdtemp

from airflow.decorators import dag, task
from airflow.utils.trigger_rule import TriggerRule
from bing_etl import model, warehouse


@dag(dag_id="bing_daily", start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
     schedule=None, catchup=False, max_active_runs=1, tags=["advertising"])
def pipeline():
    @task
    def extract():
        source = Path(os.environ.get("BING_INPUT", "/project/data/BING_MultiDays.csv"))
        folder = Path(mkdtemp(prefix="bing-"))
        return str(shutil.copyfile(source, folder / "report.csv"))

    @task(retries=1, retry_delay=timedelta(seconds=5))
    def load_and_reconcile(snapshot, validated):
        return warehouse.publish(snapshot, validated)

    @task(trigger_rule=TriggerRule.ALL_SUCCESS)
    def cleanup(raw):
        shutil.rmtree(Path(raw).parent)

    raw = extract()
    validated = task(model.validate)(raw)
    star = task(model.transform)(validated)
    loaded = load_and_reconcile(star, validated)
    loaded >> cleanup(raw)


workflow = pipeline()
