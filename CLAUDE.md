# Istanbul Mobility Data Platform

A serverless data pipeline on AWS that collects Istanbul's public transport and traffic data
from the İBB Open Data Portal and traffic API, models it in SQL with dbt, tests its quality, and
publishes a static report. Built solo in 7 days by Huthifa, **to learn** SQL and data engineering.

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
- Account limit: Lambda memory max **512 MB** (free plan). Code must stream, never load whole files into memory.
- Athena queries go through the `imdp` workgroup: 10 GB per-query limit (a month of raw CSV is up to 1.8 GB).
- GitHub Actions uses OIDC role `imdp-gha-ingest`: trusted only for
  `repo:Huthifa@29282784/Istanbul-Mobility-Data-Platform@1485004484:ref:refs/heads/main`,
  can only list/read/write the raw bucket. Max session 12 h (long backfills).
  GitHub's OIDC `sub` includes immutable owner/repo IDs; the plain `repo:owner/name:...` format doesn't match.
  New roles (Day 4 plan/deploy) must use the same format.
- Never use root credentials or long-term access keys.

## Architecture

- **Sources:** İBB Open Data Portal (CKAN) dataset `hourly-public-transport-data-set` (frozen archive),
  file list via `/api/3/action/package_show?id=<slug>`; and the live traffic index API (see Data notes).
- **Ingestion:** a self-hosted GitHub Actions runner on my laptop (`istanbul-laptop`, label `imdp-turkey`),
  because data.ibb.gov.tr and api.ibb.gov.tr block non-Turkish / cloud IPs (tested from Lambda in
  eu-north-1 and from GitHub-hosted runners: connection timeouts). Workflow `.github/workflows/ingest.yml`,
  daily 03:00 UTC (06:00 Istanbul) + manual runs; jobs wait up to 24 h if the laptop is off.
  Code: `ingest/handler.py`, entry point `ingest/run.py` (options via `INGEST_ONLY`, `INGEST_SINCE`, `INGEST_DAYS`).
  Downloads only new or changed files (resource id + `last_modified` stored as S3 metadata). Safe to rerun.
- **Raw layout:** `hourly_transport/year=YYYY/month=MM/data.csv.gz` (one file per month, gzipped; a re-uploaded
  month overwrites the old copy); `traffic_index_{hourly,daily}/fetch_date=YYYY-MM-DD/last_<N>d.json`
  (one JSON object per line). Raw content is never changed, only compressed.
- **Lambda `imdp-convert`** (`convert/handler.py`): S3 event on `raw/hourly_transport/*.csv.gz` → deletes that month in
  clean → Athena `INSERT INTO clean_hourly_transport ... WHERE year/month` → waits for the result. Idempotent.
  Manual (re)conversion: invoke with `{"year": "2024", "month": "09"}`.
- **Clean table** `clean_hourly_transport`: typed Parquet (Snappy), partitions year/month registered by `INSERT INTO`
  (no projection). `road_type` dropped (same as `transport_type_id`). Traffic data stays raw JSON; dbt reads it directly.
- **Lake:** S3 `raw` (gzipped CSV / JSON, partition projection) → `clean` (Parquet, converted by Athena) → dbt marts.
- **Transform:** dbt-athena in `dbt/` (run from that folder). Targets/schemas: `dev_huthifa` (me, default),
  `ci` (PR checks), `prod` (what the report reads). Staging = views; marts = Parquet tables in
  `s3://imdp-clean-885069197789/dbt/<schema>/<table>/`. The Athena workgroup must NOT enforce its settings
  (`enforce_workgroup_configuration = false`), otherwise dbt puts tables in the results bucket, which deletes
  everything after 7 days. Reliable transport range = variable `transport_reliable_until` in `dbt_project.yml`.
- **Data tests** (`dbt build` runs them): generic tests in `models/*/_*.yml`; singular tests in `dbt/tests/`.
  Fail: negative counts, duplicate rows in marts, a missing month. Warn: volume collapse (flags the 2020–2021
  curfews, all explainable), missing traffic days (~27 known), API entries without a date (fetch of 2026-12-22).
  Source freshness on the daily traffic feed: warn after 2 days, error after 4.
- **dbt in CI/CD:** PRs run `dbt build --target ci` (role `imdp-gha-dbt-ci`, may only write the `ci` database).
  Merges run `dbt build --target prod` after terraform apply (role `imdp-gha-dbt-prod`, only `prod`).
  `dbt-daily.yml` runs after every successful ingest: freshness + `dbt build --select tag:daily` (live traffic
  models and the Q4 mart only; the transport archive is frozen, so its marts rebuild only on merges).
  It shares the concurrency group `deploy` with deploy.yml, so prod is never built twice at once.
  dbt version pinned in `dbt/requirements.txt` (same as my laptop).
- **Report:** `report/` builds a static HTML page published to GitHub Pages.
- **Alerts:** SNS topic `imdp-alerts` emails me: CloudWatch alarm `imdp-convert-errors`; the ingest workflow
  (`ingest/alert.py`) and dbt-daily publish there when they fail. Email address lives in `infra/terraform.tfvars` (gitignored).

## Data notes

Full details: `notebooks/day0_explore.ipynb`, `docs/report-questions.md`, `docs/numbers.md`.

- **Transport** (`hourly-public-transport-data-set`): 60 monthly CSVs, Jan 2020 – Dec 2024, frozen since Jan 2025.
  ~68 GB total, up to 1.8 GB / ~18M rows per month. Month is only in the Turkish file name ("Ocak 2020 ...").
  Old files can be re-uploaded → a file is new if its resource id is new or `last_modified` changed.
- Grain: date × hour × line × station × card type × transfer type. `transport_type_id`: 1 = road, 2 = rail, 3 = sea.
  `road_type` = mode as Turkish text (decode from the id instead). `transfer_type` = Normal / Transfer.
- Reliable range: Jan 2020 – Jul 2024 (55 months, 701.7 M raw rows in total). Oct 2021 is complete
  (portal size metadata was wrong). Aug–Oct 2024 partial, Nov–Dec 2024 empty. Lockdown dips Apr–May 2020 and Apr–May 2021 are real.
- **Traffic index API** (live): `https://api.ibb.gov.tr/tkmservices/api/TrafficData/v1/TrafficIndexHistory/{days}/{period}`.
  Rolling window (`N/H` = 24N+1 rows). Daily data since Dec 2015, hourly since ≥ Nov 2025. Times are Istanbul local, no TZ.
  ~27 missing days / hours. Header says XML, body is JSON. Needs `Accept: application/json` and a real User-Agent.

## Repo layout

```
infra/            Terraform (infra/bootstrap/ = state bucket, local state, don't touch)
ingest/           Ingestion code (runs on the self-hosted runner) + unit tests in ingest/tests/
dbt/              dbt project
report/           report builder
docs/             report questions, real numbers
notebooks/        Day 0 exploration
.github/workflows CI/CD and the ingest workflow
```

## Infrastructure

- State: S3 bucket `imdp-tfstate-885069197789`, key `main/terraform.tfstate`, `use_lockfile = true`.
- **CI/CD (GitHub-hosted runners):** `ci.yml` on every PR: ruff, unit tests, terraform fmt/validate/plan
  (role `imdp-gha-plan`, ReadOnlyAccess, plan with `-lock=false`), plan posted as a PR comment.
  `deploy.yml` on every merge to `main`: terraform apply (role `imdp-gha-deploy`, AdministratorAccess).
  Checks `test`, `dbt` and `terraform` are required to merge.
- The deploy role only trusts `...:environment:production`; the `production` environment only allows `main`.
  So the ingest workflow (main, no environment) can't use it. Plan role trusts `...:pull_request`.
- **I don't run `terraform apply` from my laptop any more** (only `plan`). Exception: changes CI can't make
  for itself, like creating or changing the CI roles in `infra/github_ci.tf`.
- Terraform needs `alert_email`: locally from `infra/terraform.tfvars` (gitignored), in CI from the
  repository secret `ALERT_EMAIL`. The variable is `sensitive`, so it never shows in plans.
- `.terraform.lock.hcl` has hashes for windows_amd64 and linux_amd64. After adding or upgrading a provider:
  `terraform providers lock -platform=windows_amd64 -platform=linux_amd64`.
- The Lambda zip uses `output_file_mode = "0644"`, so Windows and Linux build the same hash.

## Before every push

```powershell
aws login
terraform -chdir=infra fmt -check; terraform -chdir=infra validate; terraform -chdir=infra plan
ruff check .            # same version as CI: pip install "ruff==0.16.9"
python -m pytest ingest convert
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
- **Never add a `pull_request` trigger to a workflow that uses the self-hosted runner.** Runner workflows only
  use `schedule` and `workflow_dispatch`. Fork PRs need approval (repo setting).
- Workflow inputs go into scripts through `env:`, never pasted into `run:` lines (shell injection).
- Don't create AWS clients at import time; create them on first use. Unit tests and CI must import code without AWS credentials.
- boto3 with `aws login` needs `pip install "botocore[crt]"`.
- The runner can't install software (NETWORK SERVICE, no admin). Python 3.13 is installed machine-wide in
  `C:\Program Files\Python313`; the workflow makes a venv `.venv-runner` per run. Don't use `actions/setup-python`.
  (3.12 is installed per-user for development; Windows allows one install per version, so the runner uses 3.13.)
- Run tests from the repo root: `python -m pytest ingest convert`.