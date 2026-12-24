"""Execute the real DAG locally without starting a scheduler or web server."""
from bing_daily import workflow

if __name__ == "__main__":
    result = workflow.test()
    if result.state != "success":
        raise SystemExit(f"Airflow run ended in {result.state}")
