-- Q2. How has public transport use changed month by month and year by year?
-- Passengers per month and mode, next to the same month one year earlier.

with monthly as (

    select
        date_parse(year || '-' || month || '-01', '%Y-%m-%d') as month_start,
        transport_mode,
        sum(passengers)                                       as passengers,
        sum(passages)                                         as passages
    from {{ ref('stg_transport') }}
    where is_reliable_month
    group by 1, 2

)

select
    cast(cur.month_start as date)                           as month_start,
    cur.transport_mode,
    cur.passengers,
    cur.passages,
    prev.passengers                                         as passengers_year_before,
    round(100.0 * (cur.passengers - prev.passengers) / prev.passengers, 1) as yoy_change_pct
from monthly as cur
left join monthly as prev
    on  prev.transport_mode = cur.transport_mode
    and prev.month_start    = date_add('year', -1, cur.month_start)
