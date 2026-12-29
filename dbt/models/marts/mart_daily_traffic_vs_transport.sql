-- Q3. Which days have the worst traffic, and does heavy traffic go with more or fewer public transport trips?
-- One row per day (reliable transport months only) with total passengers and the daily traffic index.

with transport_per_day as (

    select
        travel_date,
        is_weekend,
        sum(passengers) as passengers,
        sum(passages)   as passages
    from {{ ref('stg_transport') }}
    where is_reliable_month
    group by 1, 2

)

select
    t.travel_date                                            as day,
    case when t.is_weekend then 'weekend' else 'weekday' end as day_type,
    t.passengers,
    t.passages,
    d.traffic_index
from transport_per_day as t
left join {{ ref('stg_traffic_daily') }} as d
    on d.traffic_date = t.travel_date
