import pandas as pd

from report.build_report import (
    build_page,
    prepare,
    q1_finding,
    q2_finding,
    q3_finding,
    q4_finding,
)


def sample_frames():
    """Small fake marts, shaped like Athena's output (everything as text)."""
    q1 = pd.DataFrame(
        [(m, d, str(h), str((1000 if d == "weekday" else 600) * (3 if h == 18 else 1)))
         for m in ["road", "rail", "sea"] for d in ["weekday", "weekend"] for h in range(24)],
        columns=["transport_mode", "day_type", "travel_hour", "avg_passengers_per_day"],
    )
    months = pd.date_range("2020-01-01", "2023-12-01", freq="MS")
    q2 = pd.DataFrame(
        [(str(m.date()), mode, str(1_000_000 * (1 + (m.year - 2020) * 0.5))) for m in months for mode in ["road", "rail"]],
        columns=["month_start", "transport_mode", "passengers"],
    )
    days = pd.date_range("2024-01-01", periods=60)
    q3 = pd.DataFrame(
        [(str(d.date()), "weekend" if d.dayofweek >= 5 else "weekday", str(5_000_000 + i * 10_000), str(30 + i % 20))
         for i, d in enumerate(days)],
        columns=["day", "day_type", "passengers", "traffic_index"],
    )
    q4 = pd.DataFrame(
        [(str(d.date()), str(40 + i), str(35.0), str(5.0 + i), "10") for i, d in enumerate(pd.date_range("2026-12-22", periods=7))],
        columns=["traffic_date", "traffic_index", "avg_index_previous_years", "difference", "years_counted"],
    )
    return prepare(q1, q2, q3, q4)


def test_q1_finding_names_the_peak():
    q1, *_ = sample_frames()
    assert q1_finding(q1).startswith("Weekday rush hour is 18:00")


def test_q2_finding_compares_januaries():
    _, q2, *_ = sample_frames()
    text = q2_finding(q2)
    assert "150% above pre-COVID levels (January 2023 vs January 2020)" in text


def test_q3_finding_reports_correlation():
    _, _, q3, _ = sample_frames()
    assert "r = " in q3_finding(q3)


def test_q4_finding_direction():
    *_, q4 = sample_frames()
    assert "above" in q4_finding(q4)


def test_page_builds():
    page = build_page(sample_frames())
    assert page.startswith("<!DOCTYPE html>")
    assert page.count("<section>") == 4
