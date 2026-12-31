-- Q1's mart must have exactly one row per transport mode × day type × hour (no duplicate hours).

select transport_mode, day_type, travel_hour, count(*) as rows_found
from {{ ref('mart_hourly_by_mode') }}
group by 1, 2, 3
having count(*) > 1
