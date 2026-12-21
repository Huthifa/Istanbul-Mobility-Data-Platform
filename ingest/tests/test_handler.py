import urllib.error

import pytest

from ingest.handler import (
    is_retryable,
    month_from_name,
    needs_download,
    traffic_key,
    transport_key,
    with_retries,
)

ALL_MONTHS = [
    ("Ocak 2020 Toplu Ulaşım Verisi", ("2020", "01")),
    ("Şubat 2020 Toplu Ulaşım Verisi", ("2020", "02")),
    ("Mart 2021 Toplu Ulaşım Verisi", ("2021", "03")),
    ("Nisan 2021 Toplu Ulaşım Verisi", ("2021", "04")),
    ("Mayıs 2022 Toplu Ulaşım Verisi", ("2022", "05")),
    ("Haziran 2022 Toplu Ulaşım Verisi", ("2022", "06")),
    ("Temmuz 2023 Toplu Ulaşım Verisi", ("2023", "07")),
    ("Ağustos 2023 Toplu Ulaşım Verisi", ("2023", "08")),
    ("Eylül 2024 Toplu Ulaşım Verisi", ("2024", "09")),
    ("Ekim 2024 Toplu Ulaşım Verisi", ("2024", "10")),
    ("Kasım 2024 Toplu Ulaşım Verisi", ("2024", "11")),
    ("Aralık 2024 Toplu Ulaşım Verisi", ("2024", "12")),
]


@pytest.mark.parametrize("name, expected", ALL_MONTHS)
def test_all_months(name, expected):
    assert month_from_name(name) == expected


@pytest.mark.parametrize("bad_name", [
    "Foo 2020 Toplu Ulaşım Verisi",   # unknown month
    "Ocak",                           # no year
    "Ocak 20 Toplu Ulaşım Verisi",    # year not 4 digits
])
def test_bad_names_raise(bad_name):
    with pytest.raises(ValueError):
        month_from_name(bad_name)


def test_transport_key():
    assert transport_key("hourly_transport", "2020", "02") == "hourly_transport/year=2020/month=02/data.csv.gz"


def test_traffic_key():
    assert traffic_key("traffic_index_hourly", "2026-12-10", 7) == "traffic_index_hourly/fetch_date=2026-12-10/last_7d.json"


META = {"resource-id": "abc", "last-modified": "2024-10-25T12:00:00"}


def test_download_when_missing():
    assert needs_download(None, "abc", "2024-10-25T12:00:00") is True


def test_skip_when_same():
    assert needs_download(META, "abc", "2024-10-25T12:00:00") is False


def test_download_when_reuploaded():
    assert needs_download(META, "abc", "2025-01-01T00:00:00") is True


def test_download_when_new_resource():
    assert needs_download(META, "xyz", "2024-10-25T12:00:00") is True


NO_WAIT = {"delays": (0, 0, 0), "sleep": lambda seconds: None}


def test_retries_then_succeeds():
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise TimeoutError("server did not answer")
        return "ok"

    assert with_retries(flaky, "test", **NO_WAIT) == "ok"
    assert len(calls) == 3


def test_gives_up_after_all_attempts():
    calls = []

    def always_fails():
        calls.append(1)
        raise TimeoutError("server did not answer")

    with pytest.raises(TimeoutError):
        with_retries(always_fails, "test", **NO_WAIT)
    assert len(calls) == 4  # 1 try + 3 retries


def test_no_retry_on_404():
    calls = []

    def not_found():
        calls.append(1)
        raise urllib.error.HTTPError("https://example.com", 404, "Not Found", None, None)

    with pytest.raises(urllib.error.HTTPError):
        with_retries(not_found, "test", **NO_WAIT)
    assert len(calls) == 1


@pytest.mark.parametrize("exc, expected", [
    (TimeoutError(), True),
    (ConnectionResetError(), True),
    (urllib.error.URLError("timed out"), True),
    (urllib.error.HTTPError("u", 503, "Unavailable", None, None), True),
    (urllib.error.HTTPError("u", 429, "Too Many Requests", None, None), True),
    (urllib.error.HTTPError("u", 404, "Not Found", None, None), False),
    (ValueError("bad name"), False),
])
def test_is_retryable(exc, expected):
    assert is_retryable(exc) is expected
