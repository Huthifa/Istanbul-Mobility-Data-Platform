import pytest

from convert.handler import (
    build_insert_sql,
    check_partition,
    clean_prefix,
    partition_from_key,
    partitions_from_event,
)


def test_partition_from_key():
    assert partition_from_key("hourly_transport/year=2024/month=09/data.csv.gz") == ("2024", "09")


@pytest.mark.parametrize("key", [
    "hourly_transport/year=2024/month=09/other.csv.gz",    # wrong file name
    "traffic_index_daily/fetch_date=2026-12-21/last_7d.json",  # another dataset
    "hourly_transport/year=2024/month=13/data.csv.gz",     # no month 13
    "hourly_transport/year=24/month=09/data.csv.gz",       # 2-digit year
])
def test_partition_from_key_rejects(key):
    with pytest.raises(ValueError):
        partition_from_key(key)


def test_s3_event_with_url_encoded_key():
    event = {"Records": [{"s3": {"object": {"key": "hourly_transport/year%3D2021/month%3D10/data.csv.gz"}}}]}
    assert partitions_from_event(event) == [("2021", "10")]


def test_direct_event():
    assert partitions_from_event({"year": "2024", "month": "09"}) == [("2024", "09")]


def test_unknown_event_raises():
    with pytest.raises(ValueError):
        partitions_from_event({"hello": "world"})


def test_clean_prefix():
    assert clean_prefix("2024", "09") == "hourly_transport/year=2024/month=09/"


def test_insert_sql_targets_one_month():
    sql = build_insert_sql("2024", "09")
    assert "INSERT INTO imdp.clean_hourly_transport" in sql
    assert "WHERE year = '2024' AND month = '09'" in sql


@pytest.mark.parametrize("year, month", [
    ("2024", "9"),                  # month needs 2 digits
    ("2024'; DROP TABLE x; --", "09"),  # SQL injection attempt
    ("2024", "00"),
])
def test_check_partition_rejects(year, month):
    with pytest.raises(ValueError):
        check_partition(year, month)
