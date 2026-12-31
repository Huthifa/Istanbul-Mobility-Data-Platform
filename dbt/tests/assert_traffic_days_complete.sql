-- Gap test: every day between the first and last day of the daily traffic index should be there.
-- severity = warn: the API is known to miss ~27 days since 2016. New gaps show up here.

{{ config(severity = 'warn', tags = ['daily']) }}

with bounds as (

    select min(traffic_date) as first_day, max(traffic_date) as last_day
    from {{ ref('stg_traffic_daily') }}

),

expected as (

    select d as traffic_date
    from bounds
    cross join unnest(sequence(first_day, last_day, interval '1' day)) as t(d)

)

select e.traffic_date as missing_day
from expected as e
left join {{ ref('stg_traffic_daily') }} as s on s.traffic_date = e.traffic_date
where s.traffic_date is null
