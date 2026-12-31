-- Every month from Jan 2020 to the last reliable month must have transport data: no holes in the series.

with expected as (

    select month_start
    from unnest(
        sequence(
            date '2020-01-01',
            cast(date_parse('{{ var("transport_reliable_until") }}-01', '%Y-%m-%d') as date),
            interval '1' month
        )
    ) as t(month_start)

),

found as (

    select distinct cast(date_parse(year || '-' || month || '-01', '%Y-%m-%d') as date) as month_start
    from {{ ref('stg_transport') }}
    where is_reliable_month

)

select e.month_start as missing_month
from expected as e
left join found as f on f.month_start = e.month_start
where f.month_start is null
