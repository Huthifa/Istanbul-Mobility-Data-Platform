-- One row per hour (Istanbul local time, as the API sends it). Same dedup rule as the daily model.

with parsed as (

    select
        date_parse(trafficindexdate, '%Y-%m-%dT%H:%i:%s') as traffic_hour_local,
        trafficindex                                      as traffic_index,
        date(fetch_date)                                  as fetched_on,
        row_number() over (
            partition by trafficindexdate
            order by fetch_date desc
        )                                                 as fetch_rank
    from {{ source('imdp', 'raw_traffic_index_hourly') }}
    where trafficindexdate is not null   -- the API sometimes sends empty entries (e.g. fetch of 2026-12-22)

)

select
    traffic_hour_local,
    cast(traffic_hour_local as date)     as traffic_date,
    hour(traffic_hour_local)             as traffic_hour,
    day_of_week(traffic_hour_local)      as iso_day_of_week,
    traffic_index,
    fetched_on
from parsed
where fetch_rank = 1