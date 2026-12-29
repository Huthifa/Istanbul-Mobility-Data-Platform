-- Q1. When are the busiest hours on road, rail and sea, and how do weekdays differ from weekends?
-- Average passengers per day, for each hour × mode × day type.

with per_day_hour as (

    select
        travel_date,
        travel_hour,
        transport_mode,
        is_weekend,
        sum(passengers) as passengers
    from {{ ref('stg_transport') }}
    where is_reliable_month
    group by 1, 2, 3, 4

)

select
    transport_mode,
    case when is_weekend then 'weekend' else 'weekday' end as day_type,
    travel_hour,
    avg(passengers)                                        as avg_passengers_per_day,
    count(*)                                               as days_counted
from per_day_hour
group by 1, 2, 3
