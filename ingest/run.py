"""Run the ingestion outside Lambda (on the self-hosted runner).
Options come from environment variables, not the command line."""
import os

from ingest.handler import lambda_handler

event = {}
for name in ("only", "since", "days"):
    value = os.environ.get(f"INGEST_{name.upper()}", "").strip()
    if value:
        event[name] = value

print(lambda_handler(event, None))