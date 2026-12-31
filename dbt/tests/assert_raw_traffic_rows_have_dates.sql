-- Report API responses with entries that have no date (staging drops them).
-- severity = warn: one bad fetch shouldn't stop the pipeline, but I want to know about it.

{{ config(severity = 'warn', tags = ['daily']) }}

select 'daily' as feed, fetch_date, count(*) as rows_without_date
from {{ source('imdp', 'raw_traffic_index_daily') }}
where trafficindexdate is null
group by 1, 2

union all

select 'hourly' as feed, fetch_date, count(*) as rows_without_date
from {{ source('imdp', 'raw_traffic_index_hourly') }}
where trafficindexdate is null
group by 1, 2