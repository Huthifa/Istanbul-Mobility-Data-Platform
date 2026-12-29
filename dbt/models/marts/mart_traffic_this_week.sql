-- Q4 (live). How does this week's traffic compare with the same week in past years?
-- The last 7 complete days, each next to the average of the same ISO week and weekday in earlier years.
-- Rebuilt every day, so the report changes daily.

with daily as (

    select
        traffic_date,
        traffic_index,
        year_of_week(traffic_date) as iso_year,
        least(week(traffic_date), 52) as iso_week,   -- week 53 only exists in some years: compare it with week 52
        day_of_week(traffic_date)  as iso_day_of_week
    from {{ ref('stg_traffic_daily') }}
    where is_complete

),

last_day as (

    select max(traffic_date) as day from daily

),

this_week as (

    select d.*
    from daily as d
    cross join last_day as l
    where d.traffic_date > date_add('day', -7, l.day)

),

history as (

    select
        iso_week,
        iso_day_of_week,
        avg(traffic_index)         as avg_index_previous_years,
        count(distinct iso_year)   as years_counted
    from daily
    where iso_year < (select max(iso_year) from this_week)
    group by 1, 2

)

select
    w.traffic_date,
    w.iso_week,
    w.iso_day_of_week,
    w.traffic_index,
    round(h.avg_index_previous_years, 1)                     as avg_index_previous_years,
    round(w.traffic_index - h.avg_index_previous_years, 1)   as difference,
    h.years_counted
from this_week as w
left join history as h
    on  h.iso_week        = w.iso_week
    and h.iso_day_of_week = w.iso_day_of_week
