# Istanbul Mobility Data Platform

A serverless data pipeline on AWS that collects Istanbul's public transport and traffic data
from the İBB Open Data Portal every day, models it in SQL with dbt, tests its quality, and
publishes a static report. Built solo in 14 days by Huthifa, **to learn** SQL and data engineering.

## How to work with me (most important)

I am learning. The goal is that I understand everything in this repo, not that it gets written fast.

1. **Explain before writing.** Explain the concept and the approach in a few sentences, then wait.
2. **Don't write whole files unless asked.** Point at what to change, or write small pieces.
3. **I write the core logic.** Always by hand: IAM policies, dbt SQL models, data tests,
   and the "which files are new" logic in ingestion. You may do boilerplate (config, test
   scaffolding, repetitive Terraform blocks, workflow YAML) when asked, and review everything.
4. **Review, don't rubber-stamp.** Point out real problems, including security and cost.
5. **Never run anything I can't explain.** Especially `terraform apply`/`destroy` and anything
   touching IAM. Show the command and explain it; I run it.

## AWS rules

- Account `885069197789`, AWS's new experience (Builder ID sign-in, no IAM users).
  Region **eu-north-1** (Stockholm) for everything. Local CLI access via `aws login`.
- Shared with Job Market Radar. Every resource name starts with `imdp-`, and every resource is
  tagged `project = "istanbul-mobility-data"` and `owner = "huthifa"` (via `default_tags`).
  Never modify anything named `jmr-`.
- Free plan with credits. Target cost: under $1/month. Nothing that bills by the hour
  (NAT gateways, load balancers, RDS, always-on containers, public IPv4) without asking first.
- Athena queries go through the `imdp-` workgroup, which has a per-query scan limit.
- Never use root credentials or long-term access keys.
- - Account limit: Lambda memory max **512 MB** (free plan). Code must stream, never load whole files into memory.
- GitHub Actions uses OIDC role `imdp-gha-ingest`: trusted only for `repo:Huthifa/Istanbul-Mobility-Data-Platform:ref:refs/heads/main`,
  can only list/read/write the raw bucket. Max session 12 h (long backfills).

## Architecture

- **Source:** İBB Open Data Portal (CKAN). Datasets: `hourly-public-transport-data-set`,
  `istanbul-trafik-indeksi`. File list via `/api/3/action/package_show?id=<slug>`.
- **Ingestion:** a self-hosted GitHub Actions runner on my laptop (`istanbul-laptop`, label `imdp-turkey`),
  because data.ibb.gov.tr and api.ibb.gov.tr block non-Turkish / cloud IPs (tested from Lambda in
  eu-north-1 and from GitHub-hosted runners: connection timeouts). Workflow `.github/workflows/ingest.yml`,
  daily 03:00 UTC (06:00 Istanbul) + manual runs; jobs wait up to 24 h if the laptop is off.
  Code: `ingest/handler.py`, entry point `ingest/run.py` (options via `INGEST_ONLY`, `INGEST_SINCE`, `INGEST_DAYS`).
  Downloads only new or changed files (resource id + `last_modified` stored as S3 metadata). Safe to rerun.
- **Raw layout:** `hourly_transport/year=YYYY/month=MM/data.csv.gz` (one file per month, gzipped);
  `traffic_index_{hourly,daily}/fetch_date=YYYY-MM-DD/last_<N>d.json` (one JSON object per line).
- **Lambda `imdp-ingest`:** deployed but can't reach İBB. To be repurposed on Day 3 (S3 event → Athena conversion).
- **Lake:** S3 `raw` (CSV as downloaded, never edited) → `clean` (Parquet, typed) →
  dbt marts in Athena. Partitions: `<dataset>/year=YYYY/month=MM/`. Glue partition projection.
- **Transform:** dbt-athena in `dbt/`. Schemas: `dev_huthifa` (me), `prod` (pipeline), `pr_<n>` (CI).
- **Report:** `report/` builds a static HTML page published to GitHub Pages.
- **Alerts:** failures email me through SNS.

## Data notes

Full details: `notebooks/day0_explore.ipynb`, `docs/report-questions.md`.

- **Transport** (`hourly-public-transport-data-set`): 60 monthly CSVs, Jan 2020 – Dec 2024, frozen since Jan 2025.
  ~68 GB total, up to 1.8 GB / ~18M rows per month. Month is only in the Turkish file name ("Ocak 2020 ...").
  Old files can be re-uploaded → a file is new if its resource id is new or `last_modified` changed.
- Grain: date × hour × line × station × card type × transfer type. `transport_type_id`: 1 = road, 2 = rail, 3 = sea.
  `road_type` = mode as Turkish text (decode from the id instead). `transfer_type` = Normal / Transfer.
- Reliable range: Jan 2020 – Jul 2024, minus Oct 2021 (truncated). Aug–Oct 2024 partial, Nov–Dec 2024 empty.
- **Traffic index API** (live): `https://api.ibb.gov.tr/tkmservices/api/TrafficData/v1/TrafficIndexHistory/{days}/{period}`.
  Rolling window (`N/H` = 24N+1 rows). Daily data since Dec 2015, hourly since ≥ Nov 2025. Times are Istanbul local, no TZ.
  ~27 missing days / hours. Header says XML, body is JSON.
- Athena workgroup `imdp`: 10 GB per-query limit (a month of raw CSV is up to 1.8 GB).

## Repo layout

```
infra/            Terraform (infra/bootstrap/ = state bucket, local state, don't touch)
ingest/           Lambda code + unit tests
dbt/              dbt project
report/           report builder
.github/workflows CI/CD
```

## Infrastructure

- State: S3 bucket `imdp-tfstate-885069197789`, key `main/terraform.tfstate`, `use_lockfile = true`.
- Until Day 9 I apply from my laptop. From Day 9, merging to `main` applies through GitHub Actions
  (OIDC roles `imdp-gha-plan` for PRs, `imdp-gha-deploy` for `main`), and I only plan locally.

## Before every push

```powershell
aws login
terraform -chdir=infra fmt -check; terraform -chdir=infra validate; terraform -chdir=infra plan
ruff check .
python -m pytest ingest
cd dbt; dbt build; cd ..
```

## Conventions

- Never commit to `main`. Branch (`infra/<topic>`, `ingest/<topic>`, `dbt/<topic>`, `chore/<topic>`),
  PR, CI green, merge. Commit at the end of every working session.
- Add files by name, never `git add .`.
- Files are UTF-8 without BOM, LF line endings. Don't create files with PowerShell's `>` (writes UTF-16).
- `.gitignore` patterns without a leading `/` match at any depth; anchor root-only folders (`/data/`).
- If I ran `aws configure export-credentials ... | Invoke-Expression`, remove those env variables
  afterwards, or Terraform keeps using them after they expire.
- Never commit Terraform state, `.env`, keys or downloaded data.
- - **Never add a `pull_request` trigger to a workflow that uses the self-hosted runner.** Runner workflows only
  use `schedule` and `workflow_dispatch`. Fork PRs need approval (repo setting).
- Workflow inputs go into scripts through `env:`, never pasted into `run:` lines (shell injection).
- Don't create AWS clients at import time; create them on first use. Unit tests and CI must import code without AWS credentials.
- boto3 with `aws login` needs `pip install "botocore[crt]"`.
- The runner needs `Set-ExecutionPolicy RemoteSigned -Scope LocalMachine` (it runs as NETWORK SERVICE, not my user).
- Run tests from the repo root: `python -m pytest ingest`.
