-- One row per day. The API returns rolling windows, so the same day arrives in many fetches:
-- keep the value from the most recent fetch, which is the most complete one.

with parsed as (

    select
        cast(date_parse(trafficindexdate, '%Y-%m-%dT%H:%i:%s') as date) as traffic_date,
        trafficindex                                                    as traffic_index,
        date(fetch_date)                                                as fetched_on,
        row_number() over (
            partition by trafficindexdate
            order by fetch_date desc
        )                                                               as fetch_rank
    from {{ source('imdp', 'raw_traffic_index_daily') }}
    where trafficindexdate is not null   -- the API sometimes sends empty entries (e.g. fetch of 2026-12-22)

)

select
    traffic_date,
    traffic_index,
    fetched_on,
    traffic_date < fetched_on as is_complete   -- the day was over when we fetched it (today's value is partial)
from parsed
where fetch_rank = 1