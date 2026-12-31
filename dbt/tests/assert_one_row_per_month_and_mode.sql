-- Q2's mart must have exactly one row per month and transport mode.

select month_start, transport_mode, count(*) as rows_found
from {{ ref('mart_monthly_by_mode') }}
group by 1, 2
having count(*) > 1
