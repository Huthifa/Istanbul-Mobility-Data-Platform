# Report questions

Decided on Day 0 (5 Dec 2026). Each question becomes one dbt mart (Day 7) and one chart in the report (Day 11).

**Reliable data range**
- Hourly public transport: Jan 2020 – Jul 2024, excluding Oct 2021 (truncated) and Aug–Dec 2024 (partial or empty). Bad months are ingested but flagged in dbt.
- Traffic index API: daily from Dec 2015 to today, hourly from at least Nov 2025 to today.
- "Traffic index" means the API's daily value (`D`) unless stated otherwise.

## Q1. When are the busiest hours on road, rail and sea, and how do weekdays differ from weekends?

- **Source:** transport
- **Columns:** `transition_date` (→ weekday or weekend), `transition_hour`, `transport_type_id`, `number_of_passage`
- **Mart:** average passages per day, by hour × mode × day type
- **Chart:** three lines (road, rail, sea) over 24 hours, weekday vs weekend

## Q2. How has public transport use changed month by month and year by year?

- **Source:** transport
- **Columns:** `transition_date` (→ year, month), `transport_type_id`, `number_of_passage`, `number_of_passenger`
- **Mart:** monthly passages per mode, with the change from the same month last year
- **Chart:** monthly line per mode, Jan 2020 – Jul 2024
- **Note:** Apr–May 2020 is low because of the COVID lockdown, not missing data. Flagged months are excluded.

## Q3. Which days and months have the worst traffic, and does heavy traffic go with more or fewer public transport trips?

- **Sources:** traffic index API (daily) and transport
- **Columns:** API `TrafficIndexDate`, `TrafficIndex`; transport `transition_date`, `number_of_passage`
- **Mart:** one row per day with the traffic index and total passages (2020–2024 overlap only)
- **Chart:** scatter of daily traffic index vs daily passages, coloured by weekday/weekend; plus the 10 worst traffic days

## Q4 (live). How does this week's traffic compare with the same week in past years?

- **Source:** traffic index API, **daily** (hourly history only goes back to Nov 2025)
- **Mart:** `mart_traffic_this_week`: the last 7 complete days, each next to the average of the same ISO week
  and weekday in earlier years (since 2016). Week 53 is compared with week 52.
- **Chart:** this week's 7 values against the multi-year average
- **Note:** rebuilt every day, so the report changes daily.

## Columns

**Needed for Q1–Q4:** `transition_date`, `transition_hour`, `transport_type_id`, `number_of_passage`, `number_of_passenger`

**Kept in clean for stretch goals:** `line`, `line_name`, `station_poi_desc_cd`, `town`, `product_kind`, `transfer_type`

**Candidates to drop from clean:**
- `road_type`: same information as `transport_type_id`
- `transaction_type_desc`: possibly the same as `product_kind`; check with `pd.crosstab(tr.product_kind, tr.transaction_type_desc)` before dropping
