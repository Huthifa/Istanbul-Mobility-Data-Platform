"""Convert one month of raw hourly transport (gzipped CSV) into the clean Parquet table.

Triggered by an S3 event when a new raw file lands, or invoked directly with
{"year": "2024", "month": "09"} to (re)convert a month by hand.

Idempotent: the month's clean files are deleted before Athena writes them again,
so converting the same month twice never duplicates rows.
"""
import json
import os
import re
import time
import urllib.parse

import boto3

CLEAN_BUCKET = os.environ.get("CLEAN_BUCKET", "")
ATHENA_WORKGROUP = os.environ.get("ATHENA_WORKGROUP", "imdp")
POLL_SECONDS = 2

RAW_KEY = re.compile(r"^hourly_transport/year=(\d{4})/month=(\d{2})/data\.csv\.gz$")
YEAR = re.compile(r"^\d{4}$")
MONTH = re.compile(r"^(0[1-9]|1[0-2])$")

# Column order must match the clean table: data columns first, partition columns (year, month) last.
INSERT_SQL = """
INSERT INTO imdp.clean_hourly_transport
SELECT
    CAST(transition_date AS date)        AS transition_date,
    CAST(transition_hour AS tinyint)     AS transition_hour,
    CAST(transport_type_id AS tinyint)   AS transport_type_id,
    NULLIF(line, '')                     AS line,
    NULLIF(line_name, '')                AS line_name,
    NULLIF(transfer_type, '')            AS transfer_type,
    CAST(number_of_passage AS bigint)    AS number_of_passage,
    CAST(number_of_passenger AS bigint)  AS number_of_passenger,
    NULLIF(product_kind, '')             AS product_kind,
    NULLIF(transaction_type_desc, '')    AS transaction_type_desc,
    NULLIF(town, '')                     AS town,
    NULLIF(station_poi_desc_cd, '')      AS station_poi_desc_cd,
    year,
    month
FROM imdp.raw_hourly_transport
WHERE year = '{year}' AND month = '{month}'
"""

_s3 = None
_athena = None


def s3():
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "eu-north-1"))
    return _s3


def athena():
    global _athena
    if _athena is None:
        _athena = boto3.client("athena", region_name=os.environ.get("AWS_REGION", "eu-north-1"))
    return _athena


def log(**fields):
    print(json.dumps(fields, ensure_ascii=False), flush=True)


# ---------------------------------------------------------------- CORE LOGIC (pure, unit-tested)

def check_partition(year, month):
    """Only accept real years and months: they go into SQL, so nothing else may get through."""
    if not (YEAR.match(str(year)) and MONTH.match(str(month))):
        raise ValueError(f"Invalid partition: year={year!r} month={month!r}")
    return str(year), str(month)


def partition_from_key(key):
    """'hourly_transport/year=2024/month=09/data.csv.gz' -> ('2024', '09')"""
    m = RAW_KEY.match(key)
    if not m:
        raise ValueError(f"Not a raw transport file: {key!r}")
    return check_partition(m.group(1), m.group(2))


def partitions_from_event(event):
    """S3 event -> one (year, month) per record. Direct call {'year', 'month'} -> one partition."""
    if "Records" in event:
        # S3 URL-encodes keys in events: '=' arrives as '%3D'
        return [partition_from_key(urllib.parse.unquote_plus(r["s3"]["object"]["key"])) for r in event["Records"]]
    if "year" in event and "month" in event:
        return [check_partition(event["year"], event["month"])]
    raise ValueError(f"Unrecognised event: {json.dumps(event)[:200]}")


def clean_prefix(year, month):
    """-> 'hourly_transport/year=2024/month=09/' (where Athena writes the month's Parquet files)"""
    return f"hourly_transport/year={year}/month={month}/"


def build_insert_sql(year, month):
    year, month = check_partition(year, month)
    return INSERT_SQL.format(year=year, month=month)


# ---------------------------------------------------------------- PLUMBING

def delete_prefix(bucket, prefix):
    deleted = 0
    for page in s3().get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
        keys = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if keys:
            s3().delete_objects(Bucket=bucket, Delete={"Objects": keys, "Quiet": True})
            deleted += len(keys)
    return deleted


def run_athena(sql):
    qid = athena().start_query_execution(QueryString=sql, WorkGroup=ATHENA_WORKGROUP)["QueryExecutionId"]
    while True:
        q = athena().get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        state = q["Status"]["State"]
        if state == "SUCCEEDED":
            stats = q.get("Statistics", {})
            return {
                "query_id": qid,
                "scanned_bytes": stats.get("DataScannedInBytes"),
                "engine_ms": stats.get("EngineExecutionTimeInMillis"),
            }
        if state in ("FAILED", "CANCELLED"):
            reason = q["Status"].get("StateChangeReason", "no reason given")
            raise RuntimeError(f"Athena query {qid} {state}: {reason}")
        time.sleep(POLL_SECONDS)


def lambda_handler(event, context):
    results = []
    for year, month in partitions_from_event(event):
        started = time.time()
        deleted = delete_prefix(CLEAN_BUCKET, clean_prefix(year, month))
        stats = run_athena(build_insert_sql(year, month))
        log(action="convert", month=f"{year}-{month}", deleted_old_files=deleted,
            seconds=round(time.time() - started, 1), **stats)
        results.append(f"{year}-{month}")
    return {"status": "ok", "converted": results}
