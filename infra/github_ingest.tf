# GitHub's OIDC provider already exists in this account (created by Job Market Radar)
data "aws_iam_openid_connect_provider" "github" {
  url = "https://token.actions.githubusercontent.com"
}

# WHO may use this role: only workflows running on main in this repo.
# GitHub's sub claim includes immutable IDs: owner Huthifa = 29282784, repo = 1485004484.
data "aws_iam_policy_document" "gha_ingest_trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [data.aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:aud"
      values   = ["sts.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["repo:Huthifa@29282784/Istanbul-Mobility-Data-Platform@1485004484:ref:refs/heads/main"]
    }
  }
}

resource "aws_iam_role" "gha_ingest" {
  name                 = "imdp-gha-ingest"
  assume_role_policy   = data.aws_iam_policy_document.gha_ingest_trust.json
  max_session_duration = 43200 # 12 h: the 68 GB backfill takes hours on home internet
}

# WHAT the role may do: read and write the raw bucket, nothing else
data "aws_iam_policy_document" "gha_ingest" {
  statement {
    sid       = "ListRawBucket"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.lake["raw"].arn]
  }

  statement {
    sid = "ReadWriteRawObjects"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
      "s3:AbortMultipartUpload",
    ]
    resources = ["${aws_s3_bucket.lake["raw"].arn}/*"]
  }

  # Lets the workflow email me through SNS when ingestion fails
  statement {
    sid       = "PublishAlerts"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]
  }
}

resource "aws_iam_role_policy" "gha_ingest" {
  name   = "imdp-gha-ingest"
  role   = aws_iam_role.gha_ingest.id
  policy = data.aws_iam_policy_document.gha_ingest.json
}

output "gha_ingest_role_arn" {
  value = aws_iam_role.gha_ingest.arn
}