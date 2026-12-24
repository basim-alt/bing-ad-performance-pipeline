"""Normalize the export and construct one complete warehouse snapshot."""
import csv
import json
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

HEADERS = """Date,Customer,Account number,Account name,Account status,Campaign name,Campaign status,Ad group ID,Ad group,Ad group status,Ad ID,Ad description,Ad distribution,Ad status,Ad title,Ad type,Tracking Template,Custom Parameters,Final Mobile URL,Final URL,Top vs. other,Display URL,Final App URL,Destination URL,Device type,Device OS,Delivered match type,BidMatchType,Language,Network,Currency code,Impressions,Clicks,Spend,Avg. position,Conversions,Assists""".split(",")

FIELDS = """report_date customer_id account_number account_name account_status
campaign_name campaign_status ad_group_id ad_group_name ad_group_status
ad_id ad_description distribution ad_status ad_title ad_type tracking_template
custom_parameters final_mobile_url final_url placement display_url final_app_url
destination_url device_type device_os delivered_match bid_match ad_language
network currency_code impressions clicks spend_cents avg_position conversions assists""".split()

# The tuples define the attributes of each distinct dimension member.
DIMS = {
    "date": ("report_date", "calendar_year", "month_number", "day_of_month"),
    "account": tuple(FIELDS[1:5]),
    "campaign": ("customer_id", "account_number", "campaign_name", "campaign_status"),
    "ad_group": ("account_number", *FIELDS[7:10]),
    "ad": ("account_number", "ad_id", "ad_description", "ad_status",
           *FIELDS[14:20], *FIELDS[21:24]),
    "delivery": ("distribution", "placement", *FIELDS[24:30]),
}
MEASURES = FIELDS[31:]
FACT = "fact_ad_performance"
KEYS = [name + "_key" for name in DIMS]
COLUMNS = {"dim_" + name: (key, *DIMS[name]) for name, key in zip(DIMS, KEYS)}
COLUMNS[FACT] = (*KEYS, "currency_code", *MEASURES, "source_line")


def normalize(values):
    if len(values) != len(FIELDS):
        raise ValueError("unexpected field count")
    row = dict(zip(FIELDS, (v.strip() or None for v in values)))
    for field in (*FIELDS[:11], "distribution", "placement", *FIELDS[24:31]):
        if not row[field]:
            raise ValueError(f"missing {field}")
    day = datetime.strptime(row["report_date"], "%m/%d/%Y").date()
    row.update(report_date=day.isoformat(), calendar_year=day.year,
               month_number=day.month, day_of_month=day.day)
    for field in ("ad_id", "ad_group_id"):
        match = re.fullmatch(r"\[([0-9]+)\]|([0-9]+)", row[field])
        if not match:
            raise ValueError(f"invalid {field}")
        row[field] = match[1] or match[2]
    if not re.fullmatch("[A-Z]{3}", row["currency_code"]):
        raise ValueError("invalid currency")
    for field in ("impressions", "clicks", "conversions", "assists"):
        if not re.fullmatch("[0-9]{1,18}", row[field] or ""):
            raise ValueError(f"invalid {field}")
        row[field] = int(row[field])
    if not re.fullmatch(r"[0-9]{1,16}(?:\.[0-9]{1,2})?", row["spend_cents"] or ""):
        raise ValueError("expected nonnegative spend with at most two decimal places")
    row["spend_cents"] = int(Decimal(row["spend_cents"]) * 100)
    position = row["avg_position"]
    if position is None:
        if row["impressions"]:
            raise ValueError("missing position with impressions")
    elif not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,4})?", position):
        raise ValueError("invalid position")
    return row


def validate(path):
    seen = {}
    target = Path(path).with_suffix(".jsonl")
    with open(path, encoding="utf-8-sig", newline="") as src, target.open("w") as out:
        reader = csv.reader(src, strict=True)
        if next(reader, None) != HEADERS:
            raise ValueError("unexpected header or column order")
        for values in reader:
            try:
                row = normalize(values)
            except ValueError as exc:
                raise ValueError(f"line {reader.line_num}: {exc}") from exc
            # A changed label or metric does not make a second observation unique.
            grain = tuple(row[k] for k in ("report_date", "customer_id", "account_number",
                          "campaign_name", "ad_group_id", "ad_id", *DIMS["delivery"],
                          "currency_code"))
            if grain in seen:
                raise ValueError(f"duplicate grain at lines {seen[grain]} and {reader.line_num}")
            seen[grain] = reader.line_num
            row["source_line"] = reader.line_num
            print(json.dumps(row), file=out)
    if not seen:
        raise ValueError("empty report")
    return str(target)


def transform(path):
    members = {name: {} for name in DIMS}
    tables = {name: [] for name in COLUMNS}
    with open(path) as src:
        for line in src:
            row = json.loads(line)
            keys = []
            for name, fields in DIMS.items():
                attrs = tuple(row[k] for k in fields)
                lookup = members[name]
                if attrs not in lookup:
                    lookup[attrs] = len(lookup) + 1
                    tables["dim_" + name].append([lookup[attrs], *attrs])
                keys.append(lookup[attrs])
            tables[FACT].append([*keys, row["currency_code"],
                                 *(row[k] for k in MEASURES), row["source_line"]])
    target = Path(path).with_suffix(".star.json")
    target.write_text(json.dumps(tables))
    return str(target)
