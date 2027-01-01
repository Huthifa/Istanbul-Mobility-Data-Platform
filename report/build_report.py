"""Build the public report: one static HTML page with four charts from the dbt marts.

Each chart answers one report question (docs/report-questions.md), and its title is the finding,
computed from the data, so the headline stays true when the data changes.

Usage:  python report/build_report.py --schema prod --out site/index.html
"""
import argparse
import html
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import boto3
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

WORKGROUP = os.environ.get("ATHENA_WORKGROUP", "imdp")
REGION = os.environ.get("AWS_REGION", "eu-north-1")
REPO_URL = "https://github.com/Huthifa/Istanbul-Mobility-Data-Platform"
MODE_COLORS = {"road": "#e4572e", "rail": "#2e86ab", "sea": "#17bebb"}


# ---------------------------------------------------------------- Athena

def run_query(sql):
    """Run one query in the imdp workgroup and return the result as a DataFrame (all columns as text)."""
    athena = boto3.client("athena", region_name=REGION)
    qid = athena.start_query_execution(QueryString=sql, WorkGroup=WORKGROUP)["QueryExecutionId"]
    while True:
        status = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
        if status["State"] == "SUCCEEDED":
            break
        if status["State"] in ("FAILED", "CANCELLED"):
            raise RuntimeError(f"Query {qid} {status['State']}: {status.get('StateChangeReason')}")
        time.sleep(1)

    rows, header = [], None
    for page in athena.get_paginator("get_query_results").paginate(QueryExecutionId=qid):
        for row in page["ResultSet"]["Rows"]:
            values = [c.get("VarCharValue") for c in row["Data"]]
            if header is None:
                header = values
            else:
                rows.append(values)
    return pd.DataFrame(rows, columns=header)


def load_marts(schema):
    q1 = run_query(f"SELECT transport_mode, day_type, travel_hour, avg_passengers_per_day FROM {schema}.mart_hourly_by_mode")
    q2 = run_query(f"SELECT month_start, transport_mode, passengers FROM {schema}.mart_monthly_by_mode")
    q3 = run_query(f"SELECT day, day_type, passengers, traffic_index FROM {schema}.mart_daily_traffic_vs_transport")
    q4 = run_query(f"SELECT traffic_date, traffic_index, avg_index_previous_years, difference, years_counted "
                   f"FROM {schema}.mart_traffic_this_week")
    return prepare(q1, q2, q3, q4)


def prepare(q1, q2, q3, q4):
    """Athena returns text: convert each column to its real type."""
    q1 = q1.astype({"travel_hour": int, "avg_passengers_per_day": float})
    q2 = q2.assign(month_start=pd.to_datetime(q2["month_start"]), passengers=q2["passengers"].astype(float))
    q3 = q3.assign(day=pd.to_datetime(q3["day"]),
                   passengers=q3["passengers"].astype(float),
                   traffic_index=pd.to_numeric(q3["traffic_index"], errors="coerce"))
    q4 = q4.assign(traffic_date=pd.to_datetime(q4["traffic_date"]),
                   traffic_index=q4["traffic_index"].astype(float),
                   avg_index_previous_years=pd.to_numeric(q4["avg_index_previous_years"], errors="coerce"),
                   difference=pd.to_numeric(q4["difference"], errors="coerce"),
                   years_counted=pd.to_numeric(q4["years_counted"], errors="coerce"))
    return q1, q2, q3, q4


# ---------------------------------------------------------------- findings (pure, unit-tested)

def q1_finding(q1):
    totals = q1.groupby(["day_type", "travel_hour"], as_index=False)["avg_passengers_per_day"].sum()
    wd = totals[totals.day_type == "weekday"].set_index("travel_hour")["avg_passengers_per_day"]
    we = totals[totals.day_type == "weekend"].set_index("travel_hour")["avg_passengers_per_day"]
    return (f"Weekday rush hour is {wd.idxmax():02d}:00 with about {wd.max() / 1000:,.0f}k passengers; "
            f"weekends peak at {we.idxmax():02d}:00 at {100 * we.max() / wd.max():.0f}% of that")


def q2_finding(q2):
    """Compare the latest January with January 2020 (before COVID), and name the low point."""
    monthly = q2.groupby("month_start")["passengers"].sum()
    januaries = monthly[monthly.index.month == 1]
    first, last = januaries.index.min(), januaries.index.max()
    change = 100 * (januaries[last] - januaries[first]) / januaries[first]
    direction = "above" if change >= 0 else "below"
    return (f"Ridership is {abs(change):.0f}% {direction} pre-COVID levels (January {last.year} vs January "
            f"{first.year}), after collapsing to {monthly.min() / 1e6:.0f}M passengers in {monthly.idxmin():%B %Y}")


def q3_finding(q3):
    weekdays = q3[(q3.day_type == "weekday")].dropna(subset=["traffic_index"])
    r = weekdays["traffic_index"].corr(weekdays["passengers"])
    worst = q3.dropna(subset=["traffic_index"]).sort_values("traffic_index", ascending=False).iloc[0]
    if r >= 0.3:
        trend = "Heavier traffic days are also busier on public transport"
    elif r <= -0.3:
        trend = "On heavier traffic days, fewer people use public transport"
    else:
        trend = "Traffic and public transport volume barely move together"
    return (f"{trend} (weekdays, r = {r:.2f}); worst traffic day: "
            f"{worst.day:%d %b %Y} (index {worst.traffic_index:.0f})")


def q4_finding(q4):
    avg_diff = q4["difference"].mean()
    direction = "above" if avg_diff >= 0 else "below"
    return (f"This week, traffic is {abs(avg_diff):.0f} index points {direction} "
            f"the average for the same week in earlier years")


# ---------------------------------------------------------------- charts

def q1_chart(q1):
    fig = px.line(q1.sort_values("travel_hour"), x="travel_hour", y="avg_passengers_per_day",
                  color="transport_mode", line_dash="day_type", color_discrete_map=MODE_COLORS,
                  line_dash_map={"weekday": "solid", "weekend": "dot"},
                  labels={"travel_hour": "Hour of day", "avg_passengers_per_day": "Passengers per day (avg)",
                          "transport_mode": "Mode", "day_type": "Day type"})
    fig.update_xaxes(dtick=2)
    return fig


def q2_chart(q2):
    fig = px.line(q2.sort_values("month_start"), x="month_start", y="passengers", color="transport_mode",
                  color_discrete_map=MODE_COLORS,
                  labels={"month_start": "Month", "passengers": "Passengers", "transport_mode": "Mode"})
    return fig


def q3_chart(q3):
    data = q3.dropna(subset=["traffic_index"])
    fig = px.scatter(data, x="traffic_index", y="passengers", color="day_type", opacity=0.6,
                     hover_data={"day": "|%d %b %Y"},
                     color_discrete_map={"weekday": "#2e86ab", "weekend": "#f6ae2d"},
                     labels={"traffic_index": "Traffic index (daily)", "passengers": "Passengers that day",
                             "day_type": "Day type"})
    return fig


def q4_chart(q4):
    data = q4.sort_values("traffic_date")
    fig = go.Figure()
    fig.add_bar(x=data.traffic_date, y=data.traffic_index, name="This week", marker_color="#e4572e")
    fig.add_scatter(x=data.traffic_date, y=data.avg_index_previous_years, name="Same week, earlier years (avg)",
                    mode="lines+markers", line={"color": "#555555"})
    fig.update_layout(xaxis_title="Day", yaxis_title="Traffic index")
    return fig


# ---------------------------------------------------------------- page

SECTIONS = [
    ("Q1. When are the busiest hours on road, rail and sea?", q1_finding, q1_chart,
     "Average passengers per day for each hour, Jan 2020 – Jul 2024. Solid = weekday, dotted = weekend."),
    ("Q2. How has public transport use changed over time?", q2_finding, q2_chart,
     "Passengers per month and mode. The dips in spring 2020 and 2021 are the COVID lockdowns."),
    ("Q3. Does heavy traffic go with more or fewer public transport trips?", q3_finding, q3_chart,
     ("One dot per day, Jan 2020 – Jul 2024. Lockdown days sit bottom-left: when people stayed home, both "
      "traffic and public transport fell, which drives much of this correlation.")),
    ("Q4 (live). How does this week's traffic compare with earlier years?", q4_finding, q4_chart,
     "The last 7 complete days vs the average of the same ISO week and weekday since 2016. Updated daily."),
]


def build_page(frames):
    parts = []
    for (question, finding, chart, note), df in zip(SECTIONS, frames):
        fig = chart(df)
        fig.update_layout(template="plotly_white", height=420, margin={"t": 20, "l": 10, "r": 10, "b": 10},
                          legend={"orientation": "h", "y": -0.2})
        parts.append(
            f"<section><h2>{html.escape(finding(df))}</h2>"
            f"<p class='q'>{html.escape(question)}</p>"
            f"{fig.to_html(full_html=False, include_plotlyjs=False)}"
            f"<p class='note'>{html.escape(note)}</p></section>"
        )
    updated = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Istanbul Mobility Report</title>
<script src="https://cdn.jsdelivr.net/npm/plotly.js-dist-min@2.35.2/plotly.min.js"></script>
<style>
  body {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif; max-width: 980px; margin: 0 auto;
         padding: 24px 16px 48px; color: #1f2933; line-height: 1.5; }}
  header h1 {{ margin-bottom: 4px; }}
  header p {{ margin-top: 0; color: #52606d; }}
  section {{ margin-top: 40px; }}
  h2 {{ font-size: 1.15rem; margin-bottom: 2px; }}
  .q {{ margin-top: 0; color: #52606d; font-size: 0.9rem; }}
  .note {{ color: #7b8794; font-size: 0.85rem; }}
  footer {{ margin-top: 48px; color: #7b8794; font-size: 0.85rem; border-top: 1px solid #e4e7eb; padding-top: 12px; }}
  a {{ color: #2e86ab; }}
</style>
</head>
<body>
<header>
  <h1>Istanbul Mobility Report</h1>
  <p>Public transport and traffic in Istanbul, from İBB open data. Updated {updated}.</p>
</header>
{''.join(parts)}
<footer>
  Data: İBB Open Data Portal (hourly public transport, 701 M rows, Jan 2020 – Jul 2024) and the İBB traffic index API
  (daily since 2016, live). Pipeline: ingestion on a self-hosted runner → S3 → Athena (Parquet) → dbt (tested)
  → this page, rebuilt every day by GitHub Actions. <a href="{REPO_URL}">Source code</a>.
</footer>
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schema", default="prod", help="Glue database with the dbt marts (prod or dev_huthifa)")
    parser.add_argument("--out", default="site/index.html", help="Where to write the page")
    args = parser.parse_args()

    page = build_page(load_marts(args.schema))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"Wrote {out} ({out.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
