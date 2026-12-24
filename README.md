# Bing advertising performance warehouse

This project loads a complete Bing performance export into MySQL 8.4 using Python and Apache Airflow 2.11. It includes the original challenge dataset, a star schema, a daily campaign view and three example queries. Keep the package private because it contains the supplied advertising data.

## Run locally

Use Docker with Compose v2 and a POSIX shell. From the extracted `bing` directory, run

```sh
docker compose build pipeline
docker compose up -d --wait warehouse
docker compose run --rm pipeline
docker compose exec -T warehouse sh -c 'mysql -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" "$MYSQL_DATABASE" < /queries/insights.sql'
```

The first build needs internet access. The warehouse runs on the internal Compose network. Set BING_PASSWORD before first startup to override the local demo password. The pipeline exits after one Airflow run. Repeat the last two commands to verify that the totals stay unchanged. Run `docker compose down` to stop the warehouse and retain the named volume.

The first query should return these values for January 11–17, 2026.

| Currency | Fact rows | Impressions | Clicks | Spend | Conversions | Assists |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| USD | 12,497 | 63,997 | 2,149 | 1,853.16 | 8 | 7 |

The second query ranks campaigns with spend and no recorded conversions during the report period. The third compares traffic by device. All eight reported conversions appear on computers. The short reporting window and potential attribution delays limit conclusions about other devices.

## Workflow and recovery

`run.py` uses Airflow's DAG.test() for a one-shot local run with real task execution and a nonzero exit on failure. No web server or scheduler is required. Airflow's internal metadata is disposable. The MySQL warehouse persists independently.

| Task | Responsibility |
| --- | --- |
| extract | Copy the read-only export into a run-specific temporary directory. |
| validate | Check the 37-column header, row widths, required fields, dates, bracketed IDs, nonnegative measures and grain. Write normalized JSON Lines. |
| transform | Assign dimension keys and write the fact and dimension records. |
| load_and_reconcile | Create missing tables, refresh the snapshot in one transaction, and compare counts and additive totals per date and currency with the validated file before committing. Retry once on failure. |
| cleanup | Remove staging files after success. Failed runs retain staging in the worker until container removal. |

Only paths pass through XCom. A validation error stops the run with a source line when available. Correct the input and rerun the complete report. DDL runs before the data transaction. Deletes run child first and inserts run parent first. A load or reconciliation failure rolls back the data changes. The intended deployment has one writer.

## Data model

See `dags/bing_etl/schema.sql` for the DDL and `dags/bing_etl/model.py` for the mapping. Each fact represents one date, customer/account, campaign name, ad group ID, ad ID, delivery combination and currency. Conflicting measures at the same grain fail validation. The fact retains the source line for investigation.

| Dimension | Members in sample | Contents |
| --- | ---: | --- |
| dim_date | 7 | US month/day/year parsed into calendar date and components |
| dim_account | 9 | Customer ID, account number, name and status |
| dim_campaign | 54 | Customer, account, campaign name and status |
| dim_ad_group | 234 | Account, group ID, name and status |
| dim_ad | 484 | Account, ad ID, creative, status, tracking and URLs |
| dim_delivery | 182 | Distribution, placement, device, OS, delivered and bid match types, language and network |

Each dimension joins directly to the fact by its surrogate key. Campaign names repeat across accounts and the export has no campaign ID. Keep customer and account identifiers in campaign comparisons. Identifiers remain text to preserve leading zeros. Each distinct attribute tuple gets a key within the snapshot. Keys may change between loads.

### Analytics and Insights Agents

Start with `v_campaign_daily` for campaign questions. It has 352 rows in the sample. For device or ad breakdowns, join the fact directly to the relevant dimensions. Joining the daily view back to individual facts can multiply totals.

- Spend uses integer cents in the fact and currency units in the view. Group monetary results by currency. This loader assumes two decimal places and whole-number conversion counts.
- Compute CTR as 100 × total clicks / total impressions, CPC as total spend / total clicks, and CPA as total spend / total conversions. Recalculate these ratios after grouping. Zero denominators yield NULL.
- Weight average position by impressions. The source includes one conversion with zero impressions and a blank position. It contributes to conversions and has no weight in position calculations.
- Give query clients read-only access to the view in a deployed environment. The demo loader has write access.

## Verification

Run all six tests from the project root with Python 3.12 and its standard library.

```sh
PYTHONPATH=dags python -m unittest discover -s tests -v
```

The tests use temporary SQLite databases with foreign keys enabled. They exercise input failures, duplicate observations, rollback, repeated loads, aggregate totals and the conversion edge case. The full Airflow DAG also ran twice locally against SQLite. Docker and a live MySQL server were unavailable in the development environment. The Compose commands above are the MySQL integration check.

To reproduce the Airflow check without Docker, use a fresh Python 3.12 virtual environment in the project root.

```sh
python -m pip install 'apache-airflow==2.11.0' 'PyMySQL[rsa]==1.1.2'
export AIRFLOW_HOME="$PWD/.airflow" AIRFLOW__CORE__LOAD_EXAMPLES=False
export PYTHONPATH="$PWD/dags" BING_INPUT="$PWD/data/BING_MultiDays.csv"
export BING_SQLITE="$PWD/demo.db"
airflow db migrate
python run.py
```

## Scope

The input is authoritative for the entire warehouse. A partial file replaces prior dates. The MVP holds dimension lookups and facts in memory and uses single-host staging. For daily incremental feeds, replace only verified complete date partitions, persist stable business keys, and track source files and watermarks. Distributed workers would need shared staging and centrally managed credentials.
