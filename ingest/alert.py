"""Email an alert through SNS when the ingest workflow fails (called from ingest.yml)."""
import os

import boto3

topic_arn = os.environ["TOPIC_ARN"]
run_url = os.environ.get("RUN_URL", "(no link)")

boto3.client("sns", region_name=os.environ.get("AWS_REGION", "eu-north-1")).publish(
    TopicArn=topic_arn,
    Subject="imdp: ingest workflow failed",
    Message=f"The daily ingestion on the self-hosted runner failed.\n\nRun: {run_url}\n",
)
print("Alert sent")
