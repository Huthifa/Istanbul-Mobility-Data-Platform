import functools
import gzip
import http.client
import json
import os
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

RAW_BUCKET = os.environ.get("RAW_BUCKET", "")
CKAN_PACKAGE_SHOW = "https://data.ibb.gov.tr/api/3/action/package_show"
TRAFFIC_API = "https://api.ibb.gov.tr/tkmservices/api/TrafficData/v1/TrafficIndexHistory/{days}/{period}"
TIME_BUDGET_MS = 5 * 60 * 1000  # stop starting new files with < 5 min left
RETRY_DELAYS = (10, 30, 90)  # seconds to wait before attempt 2, 3 and 4

# Fast, live sources first; the big archive last, so it can never delay the daily feed.
DATASETS = [
    {"name": "traffic_index_hourly", "type": "api", "period": "H", "days": 7},
    {"name": "traffic_index_daily", "type": "api", "period": "D", "days": 7},
    {"name": "hourly_transport", "type": "ckan", "ckan_id": "hourly-public-transport-data-set"},
]

HEADERS = {
    "Accept": "application/json",
    "User-Agent": "imdp-ingest/1.0 (+https://github.com/Huthifa/Istanbul-Mobility-Data-Platform)",
}

_s3 = None


def s3():
    """Create the S3 client on first use, so importing this file needs no AWS credentials."""
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "eu-north-1"))
    return _s3


def log(**fields):
    print(json.dumps(fields, ensure_ascii=False), flush=True)


# ---------------------------------------------------------------- CORE LOGIC
# Pure functions: no network, no AWS. Unit-tested in ingest/tests/.

TURKISH_MONTHS = {
    "Ocak": "01",
    "Şubat": "02",
    "Mart": "03",
    "Nisan": "04",
    "Mayıs": "05",
    "Haziran": "06",
    "Temmuz": "07",
    "Ağustos": "08",
    "Eylül": "09",
    "Ekim": "10",
    "Kasım": "11",
    "Aralık": "12",
}


def month_from_name(name):
    """'Şubat 2020 Toplu Ulaşım Verisi' -> ('2020', '02')"""
    words = name.split()
    if len(words) < 2:
        raise ValueError(f"Unexpected resource name: {name!r}")
    month_name, year = words[0], words[1]
    if month_name not in TURKISH_MONTHS:
        raise ValueError(f"Unknown month in resource name: {name!r}")
    if not (len(year) == 4 and year.isdigit()):
        raise ValueError(f"Unexpected year in resource name: {name!r}")
    return year, TURKISH_MONTHS[month_name]


def transport_key(dataset, year, month):
    """-> 'hourly_transport/year=2020/month=02/data.csv.gz'"""
    return f"{dataset}/year={year}/month={month}/data.csv.gz"


def traffic_key(dataset, fetch_date, days):
    """('traffic_index_hourly', '2026-12-10', 7) -> 'traffic_index_hourly/fetch_date=2026-12-10/last_7d.json'"""
    return f"{dataset}/fetch_date={fetch_date}/last_{days}d.json"


def needs_download(existing_metadata, resource_id, last_modified):
    """existing_metadata is None if the file isn't in S3 yet,
    otherwise a dict like {'resource-id': '...', 'last-modified': '...'}.
    Return True if we must (re)download."""
    if existing_metadata is None:
        return True  # not in S3 yet
    same_file = existing_metadata.get("resource-id") == resource_id
    same_version = existing_metadata.get("last-modified") == last_modified
    return not (same_file and same_version)  # re-download if the portal replaced or re-uploaded it


def is_retryable(exc):
    """Network hiccups and server errors are worth retrying; client errors (404, 403...) are not."""
    if isinstance(exc, urllib.error.HTTPError):  # must come first: HTTPError is a kind of URLError
        return exc.code == 429 or exc.code >= 500
    return isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead))


def with_retries(fn, what, delays=RETRY_DELAYS, sleep=time.sleep):
    """Call fn(); on a retryable error wait and try again, up to len(delays) extra times."""
    for attempt, delay in enumerate((*delays, None), start=1):
        try:
            return fn()
        except Exception as e:
            if delay is None or not is_retryable(e):
                raise
            log(action="retry", what=what, attempt=attempt, wait_seconds=delay, error=repr(e))
            sleep(delay)


# ---------------------------------------------------------------- PLUMBING

def open_url(url, timeout):
    return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout)


def get_json(url, params=None, timeout=60):
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"

    def fetch():
        with open_url(url, timeout) as resp:
            return resp.read()

    body = with_retries(fetch, url)
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise ValueError(f"Not JSON from {url}: {body[:200]!r}") from None


def head_metadata(bucket, key):
    try:
        return s3().head_object(Bucket=bucket, Key=key)["Metadata"]
    except ClientError as e:
        if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
            return None
        raise


def stream_to_s3_gzip(url, bucket, key, metadata):
    tmp = os.path.join(tempfile.gettempdir(), "download.csv.gz")
    bytes_in = 0
    with open_url(url, 120) as resp, gzip.open(tmp, "wb", compresslevel=6) as gz:
        while chunk := resp.read(8 * 1024 * 1024):
            gz.write(chunk)
            bytes_in += len(chunk)
    bytes_out = os.path.getsize(tmp)
    s3().upload_file(tmp, bucket, key, ExtraArgs={"Metadata": metadata, "ContentType": "text/csv"})
    os.remove(tmp)
    return {"bytes_in": bytes_in, "bytes_out": bytes_out}


def ingest_ckan(ds, event, time_left_ms):
    resources = get_json(CKAN_PACKAGE_SHOW, {"id": ds["ckan_id"]})["result"]["resources"]
    for r in resources:
        year, month = month_from_name(r["name"])
        if event.get("since") and f"{year}-{month}" < event["since"]:
            continue
        key = transport_key(ds["name"], year, month)
        if not needs_download(head_metadata(RAW_BUCKET, key), r["id"], r["last_modified"]):
            log(dataset=ds["name"], month=f"{year}-{month}", action="skip")
            continue
        if time_left_ms() < TIME_BUDGET_MS:
            log(dataset=ds["name"], action="stop_time_budget")
            return
        started = time.time()
        download = functools.partial(
            stream_to_s3_gzip,
            r["url"], RAW_BUCKET, key,
            {"resource-id": r["id"], "last-modified": r["last_modified"]},
        )
        stats = with_retries(download, f"{ds['name']} {year}-{month}")
        log(dataset=ds["name"], month=f"{year}-{month}", action="download",
            seconds=round(time.time() - started, 1), **stats)


def ingest_api(ds, event):
    days = int(event.get("days", ds["days"]))
    rows = get_json(TRAFFIC_API.format(days=days, period=ds["period"]), timeout=120)
    body = "\n".join(json.dumps(r) for r in rows).encode()
    fetch_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    key = traffic_key(ds["name"], fetch_date, days)
    s3().put_object(Bucket=RAW_BUCKET, Key=key, Body=body, ContentType="application/json")
    log(dataset=ds["name"], action="download", key=key, rows=len(rows), bytes=len(body))


def lambda_handler(event, context):
    event = event or {}
    time_left_ms = context.get_remaining_time_in_millis if context else (lambda: 10**9)
    errors = []
    for ds in DATASETS:
        if event.get("only") and ds["name"] != event["only"]:
            continue
        try:
            if ds["type"] == "ckan":
                ingest_ckan(ds, event, time_left_ms)
            else:
                ingest_api(ds, event)
        except Exception as e:  # noqa: BLE001 - on purpose: one failing dataset must not stop the others
            log(dataset=ds["name"], action="error", error=repr(e))
            errors.append(ds["name"])
    if errors:
        raise RuntimeError(f"Failed datasets: {errors}")  # makes the run fail -> alarm on Day 4
    return {"status": "ok"}
