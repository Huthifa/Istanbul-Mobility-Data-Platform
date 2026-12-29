-- One row per date × hour × line × station × card type × transfer type, with English names and decoded codes.
-- year/month stay as strings (the partition columns), so filters on them still skip whole months.

select
    transition_date                                   as travel_date,
    transition_hour                                   as travel_hour,
    transport_type_id,
    case transport_type_id
        when 1 then 'road'
        when 2 then 'rail'
        when 3 then 'sea'
    end                                               as transport_mode,
    day_of_week(transition_date)                      as iso_day_of_week,   -- 1 = Monday ... 7 = Sunday
    day_of_week(transition_date) >= 6                 as is_weekend,
    line,
    line_name,
    station_poi_desc_cd                               as station,
    town                                              as district,
    product_kind                                      as card_type,
    transfer_type,
    number_of_passage                                 as passages,          -- gate passes (a transfer counts again)
    number_of_passenger                               as passengers,        -- people
    year,
    month,
    year || '-' || month <= '{{ var("transport_reliable_until") }}' as is_reliable_month

from {{ source('imdp', 'clean_hourly_transport') }}
