-- Passenger and passage counts can never be negative.
-- A test passes when its query returns no rows.

select travel_date, travel_hour, transport_mode, passengers, passages
from {{ ref('stg_transport') }}
where passengers < 0 or passages < 0
