# Real numbers

Collected as I go; these become the README's "Real numbers" table and the CV bullet.

## Day 1: first Athena query on raw CSV

Data: hourly transport, Sep 2024 (one partition), raw CSV, 390,789,532 bytes, 3,958,389 rows.
Query: passages per transport mode (`SUM(number_of_passage)` grouped by `transport_type_id`).

| Metric | Value |
|---|---|
| Rows | 3,958,389 (matches pandas) |
| Data scanned | 372.70 MB (the whole file) |
| Run time | 1.886 s |
| Cost | 372.70 / 1,048,576 × $5 = **$0.0018** |
| Data actually needed (stage 3 input) | 46.17 MB (2 of 13 columns) |

CSV has to be read whole: ~88% of the bytes scanned were columns the query didn't use.
Results match pandas exactly: road 24,539,425 · rail 20,255,932 · sea 1,355,123.

## Day 2: ingestion from the self-hosted runner

| Month | Downloaded (bytes_in) | Stored gzipped (bytes_out) | Compression | Seconds |
|---|---|---|---|---|
| 2024-09 | 390,789,532 | 55,732,493 | 7.0× | 41.4 |
| 2024-10 | 274,570,733 | 39,521,876 | 6.9× | 25.7 |


Speed from home internet: ~10 MB/s. Full archive (~68 GB) → ~2 h download, ~9.7 GB in S3 (~$0.22/month).

## Day 3: same query, three storage formats


Query: passages per transport mode, Sep 2024 (one partition, 3,958,389 rows). Results identical in all three.

| Metric | Plain CSV (Day 1) | Gzipped CSV (raw) | Parquet (clean) |
|---|---|---|---|
| Data scanned | 372.70 MB | 53.15 MB | |
| Run time | 1.886 s | 6.87 s | |
| Cost per query | $0.0018 | $0.00025 | |

Gzip: 86% fewer bytes scanned, but 3.6× slower, because a .gz file can't be split, so one Athena worker reads it start to finish.