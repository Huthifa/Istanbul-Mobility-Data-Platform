-- Volume test (designed on Day 0): flag a day whose passengers fall below 20% of the average
-- for the same weekday over the previous 4 weeks. This catches partial files like Sep 2024.
-- severity = warn: real events also trigger it (lockdown curfews in 2020–2021), so it reports
-- instead of failing the build. Read the flagged days; they should all be explainable.

{{ config(severity = 'warn') }}

with per_day as (

    select
        travel_date,
        iso_day_of_week,
        sum(passengers) as passengers
    from {{ ref('stg_transport') }}
    where is_reliable_month
    group by 1, 2

),

with_baseline as (

    select
        travel_date,
        passengers,
        avg(passengers) over (
            partition by iso_day_of_week
            order by travel_date
            rows between 4 preceding and 1 preceding
        ) as avg_same_weekday_prev_4_weeks
    from per_day

)

select
    travel_date,
    passengers,
    round(avg_same_weekday_prev_4_weeks) as baseline,
    round(100.0 * passengers / avg_same_weekday_prev_4_weeks, 1) as pct_of_baseline
from with_baseline
where avg_same_weekday_prev_4_weeks is not null
  and passengers < 0.2 * avg_same_weekday_prev_4_weeks
