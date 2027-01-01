# Istanbul Mobility Data Platform

A serverless data pipeline on AWS that collects Istanbul's public transport and traffic data every day,
models it in SQL with dbt, tests its quality, and publishes a report that updates itself.

**📊 Live report: https://huthifa.github.io/Istanbul-Mobility-Data-Platform/**

Built solo in 7 working days to learn data engineering: data lake design, Athena SQL, dbt, data testing,
Terraform and CI/CD.

## What it answers

| Question | Finding (from the live report) |
|---|---|
| When are the busiest hours on road, rail and sea? | Weekday rush hour is 18:00 (~539k passengers); road peaks earlier in the morning (07:00) than rail (08:00) |
| How has public transport use changed? | Ridership is 9% above pre-COVID levels (Jan 2024 vs Jan 2020), after collapsing to 21M passengers in April 2020 |
| Does heavy traffic go with more or fewer trips? | More: busier traffic days are busier on public transport too (r = 0.58, weekdays), largely because both fell in lockdowns |
| How does this week's traffic compare with earlier years? | Rebuilt daily from the live traffic API |

## Architecture

```mermaid
flowchart LR
    subgraph IBB["İBB (Istanbul Municipality)"]
        P["Open Data Portal<br/>60 monthly CSVs, 68 GB"]
        T["Traffic index API<br/>live, daily + hourly"]
    end

    subgraph GH["GitHub Actions"]
        R["Self-hosted runner<br/>(Turkish IP)<br/>ingest.yml, daily"]
        D["dbt-daily.yml<br/>after each ingest"]
        CI["ci.yml on PRs<br/>deploy.yml on merge"]
        PG["GitHub Pages<br/>report"]
    end

    subgraph AWS["AWS (eu-north-1)"]
        RAW[("S3 raw<br/>gzipped CSV + JSON")]
        L["Lambda imdp-convert<br/>(S3 event)"]
        CL[("S3 clean<br/>Parquet")]
        A["Athena + Glue<br/>partition projection"]
        M[("dbt marts<br/>prod")]
        SNS["SNS email alerts"]
    end

    P --> R
    T --> R
    R -- "OIDC, raw only" --> RAW
    RAW -- "ObjectCreated" --> L
    L -- "INSERT INTO" --> A
    A --> CL
    D -- "dbt build + tests" --> M
    M --> D
    D --> PG
    CI -- "terraform apply, dbt build" --> AWS
    L -. "errors" .-> SNS
    R -. "failure" .-> SNS
    D -. "failure" .-> SNS
```

**Why a self-hosted runner?** İBB's servers block requests from outside Turkey and from cloud providers
(tested from Lambda in Stockholm and from GitHub-hosted runners: connection timeouts). Ingestion therefore runs
on a GitHub Actions runner on my laptop in Istanbul, and authenticates to AWS with OIDC: no stored keys.
If the laptop is off, the scheduled job waits up to 24 hours, and each fetch overlaps the last 7 days, so a
missed day fills itself in.

### Data flow
1. **Ingest** (`ingest/`): lists the portal's files through its CKAN API and downloads only new or changed
   ones (resource id + `last_modified`, stored as S3 metadata), streaming each file to S3 gzipped. Fetches the
   traffic API with a 7-day overlap. Retries timeouts and server errors.
2. **Convert** (`convert/`): an S3 event triggers a Lambda that has Athena rewrite that month as typed Parquet.
   It deletes the month first, so re-runs never duplicate rows.
3. **Model** (`dbt/`): staging views clean and deduplicate the sources; four mart tables answer one question each.
4. **Test**: 27 dbt data tests plus source freshness run on every PR, every merge and every day.
5. **Report** (`report/`): a Python script queries the marts and writes one static page with Plotly charts.
   Each chart's title is computed from the data, so the headline stays true as the data changes.

## Real numbers

| Metric | Value |
| Rows ingested | **701.7 million** (hourly transport, Jan 2020 – Oct 2024) + daily traffic since 2016 |
| Raw size | 68 GB CSV → **8.9 GB** gzipped in S3 (7× smaller) |
| Full backfill | ~1 hour from home internet |
| Same query, three formats (Sep 2024) | CSV **372.7 MB** scanned · gzip 53.2 MB · Parquet **5.0 MB** → Parquet scans **98.6% less** and runs 2.4× faster |
| Whole-dataset query (passengers per month) | 1.43 GB scanned, 1.8 s, $0.007 on Parquet (8.36 GB, 9 s on raw) |
| dbt | 7 models (3 staging views, 4 marts), 27 data tests, source freshness |
| Daily pipeline | ingest ~4 min on the runner → dbt + report ~1 min on GitHub Actions |
| Cost | **$0.56 in Dec 2026**, the build month (Athena $0.38 incl. backfill conversion and development queries, S3 $0.18, Lambda $0.00; Cost Explorer, credits excluded). Steady state: **~$0.40/month**, almost all S3 storage; nothing runs when idle. |
## Data quality

Tests that **fail** the build: null or negative counts, duplicate rows in the marts, a month missing from the
series, duplicate days after deduplication.

Tests that **warn** (they report known, explainable issues instead of blocking):
- **Volume collapse**: a day below 20% of the same weekday's 4-week average. It flags exactly 10 days since
  2020, and every one is a COVID curfew (the first weekend curfew, 12 April 2020, ran at 2.5% of normal).
  No unexplained drops, so no missing data in the reliable range.
- **Missing traffic days**: the API lacks 27 days since 2016.
- **API entries without a date**: one fetch (22 Dec 2026) returned empty entries; staging drops them.

Findings from exploring the source data:
- The transport dataset stopped updating in January 2025; Aug–Oct 2024 are partial and Nov–Dec 2024 empty.
  The reliable range (Jan 2020 – Jul 2024) is one variable in `dbt_project.yml`.
- The portal's size metadata was wrong for October 2021 (41 MB listed, the file is complete).
- The portal re-uploaded every file in October 2024, which is why ingestion tracks `last_modified`, not just
  file names.

## How it deploys

- **Every pull request** (`ci.yml`, GitHub-hosted runners): ruff, unit tests (ingestion, conversion, report),
  `dbt build` into a `ci` schema with all data tests, and `terraform plan` posted as a PR comment.
  All three checks are required to merge.
- **Every merge to `main`** (`deploy.yml`): `terraform apply`, then `dbt build` in `prod`.
- **Every day**: `ingest.yml` on the self-hosted runner, then `dbt-daily.yml` rebuilds the live models, runs
  their tests and freshness check, and publishes the report.
- **AWS access is OIDC everywhere**, one role per job with only what it needs: the PR plan role is read-only,
  the PR dbt role can only write the `ci` database, the deploy role only trusts the `production` environment
  (restricted to `main`), and the ingest role can only write the raw bucket.
- **Alerts**: a failed conversion Lambda (CloudWatch alarm), a failed ingest or a failed daily dbt run emails me
  through SNS.

## Run it yourself

Requirements: an AWS account, Terraform ≥ 1.10, Python 3.12, and (for ingestion) a machine in Turkey.

```bash
# 1. Infrastructure (after creating the state bucket in infra/bootstrap/)
cd infra && terraform init && terraform apply

# 2. Ingest (needs a Turkish IP)
RAW_BUCKET=<your raw bucket> python -m ingest.run

# 3. Models and tests
cd dbt && dbt build

# 4. Report
python report/build_report.py --schema dev_huthifa --out site/index.html
```

## Repository layout

```
infra/      Terraform: S3 lake, Glue tables, Athena workgroup, Lambda, IAM/OIDC roles, alerts
ingest/     Ingestion (CKAN files + traffic API → S3 raw), runs on the self-hosted runner
convert/    Lambda: raw month → Parquet via Athena INSERT INTO
dbt/        Staging views, marts, data tests
report/     Static report builder (Plotly)
docs/       Report questions, real numbers collected while building
notebooks/  Day 0 data exploration
```

## Limitations

- **Ingestion depends on one laptop.** If it's off for more than ~6 days, the 7-day overlap no longer covers
  the gap (a larger backfill fixes it). The next step would be a small VPS in Turkey running the same runner.
- **The transport data is frozen** at July 2024 (the source stopped updating). Only the traffic data is live.
- **The deploy role has AdministratorAccess.** Its use is restricted to `main` through the `production`
  environment, but the permissions themselves could be narrowed to the services Terraform manages.
- **Timestamps are Istanbul local time without a time zone**, as the API sends them.

## What I learned

- **Look at the data before designing anything.** My plan assumed small monthly files and a live transport
  feed. Day 0 showed 68 GB, a dataset that stopped updating in 2025, partial months, and a live traffic API
  I didn't know existed. Almost every later design decision came from that exploration.
- **The cloud isn't always allowed in.** İBB blocks requests from AWS and GitHub's servers. Instead of giving
  up on automation, I ran the ingestion on a self-hosted runner in Istanbul and gave it short-lived AWS
  credentials through OIDC, with permission to write one bucket and nothing else.
- **File format is a cost decision.** The same query scanned 372.7 MB as CSV, 53 MB gzipped and 5 MB as
  Parquet. Gzip made storage 7× cheaper but queries slower, because a gzip file can't be split; Parquet fixed both.
- **Data tests find real problems, not just planted ones.** They caught an API response with empty entries,
  and the volume test flagged days that looked like missing data but turned out to be COVID curfews. Deciding
  what should fail the build and what should only warn was a design question, not a technical one.
- **Small details cost the most time.** GitHub's OIDC subject now includes numeric IDs, so a trust policy
  copied from tutorials silently refused every login. Windows and Linux line endings gave the same Lambda code
  two different hashes. One Athena workgroup setting put my dbt tables in a bucket that deletes everything after
  7 days. Reading error messages and plans carefully mattered more than writing code quickly.
- **Honest headlines.** My first report said ridership "grew 90%", comparing against 2020, the COVID year.
  Comparing January with January before and after COVID gives the true, and more interesting, finding: 9% above
  pre-pandemic levels.
