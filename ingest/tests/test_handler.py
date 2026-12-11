import pytest

from ingest.handler import month_from_name, needs_download, traffic_key, transport_key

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