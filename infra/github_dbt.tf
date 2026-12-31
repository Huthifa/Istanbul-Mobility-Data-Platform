# dbt roles for GitHub Actions (OIDC). Two roles with the same shape but different reach:
#   imdp-gha-dbt-ci   - pull requests:                 builds into the Glue database `ci` only
#   imdp-gha-dbt-prod - jobs in environment production: builds into `prod` only (deploy + daily run)
# Both can read the source tables in `imdp`; neither can change them.

locals {
  dbt_roles = {
    ci = {
      sub    = "${local.github_repo_sub}:pull_request"
      schema = "ci"
    }
    prod = {
      sub    = "${local.github_repo_sub}:environment:production"
      schema = "prod"
    }
  }

  glue_prefix = "arn:aws:glue:eu-north-1:${local.account_id}"
}

data "aws_iam_policy_document" "gha_dbt_trust" {
  for_each = local.dbt_roles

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
      values   = [each.value.sub]
    }
  }
}

resource "aws_iam_role" "gha_dbt" {
  for_each           = local.dbt_roles
  name               = "imdp-gha-dbt-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.gha_dbt_trust[each.key].json
}

data "aws_iam_policy_document" "gha_dbt" {
  for_each = local.dbt_roles

  # Run queries, only in our workgroup
  statement {
    sid = "AthenaQueries"
    actions = [
      "athena:StartQueryExecution",
      "athena:GetQueryExecution",
      "athena:GetQueryResults",
      "athena:StopQueryExecution",
      "athena:GetWorkGroup",
    ]
    resources = [aws_athena_workgroup.imdp.arn]
  }

  # Look up catalog metadata (read-only)
  statement {
    sid = "AthenaCatalogRead"
    actions = [
      "athena:GetDataCatalog",
      "athena:ListDataCatalogs",
      "athena:ListDatabases",
      "athena:GetDatabase",
      "athena:ListTableMetadata",
      "athena:GetTableMetadata",
    ]
    resources = ["*"]
  }

  # Read the source tables and the default database
  statement {
    sid = "GlueReadSources"
    actions = [
      "glue:GetDatabase",
      "glue:GetDatabases",
      "glue:GetTable",
      "glue:GetTables",
      "glue:GetPartition",
      "glue:GetPartitions",
      "glue:BatchGetPartition",
    ]
    resources = [
      "${local.glue_prefix}:catalog",
      "${local.glue_prefix}:database/default",
      "${local.glue_prefix}:database/imdp",
      "${local.glue_prefix}:table/imdp/*",
    ]
  }

  # Full control of its own target database only (ci or prod)
  statement {
    sid     = "GlueOwnSchema"
    actions = ["glue:*"]
    resources = [
      "${local.glue_prefix}:catalog",
      "${local.glue_prefix}:database/${each.value.schema}",
      "${local.glue_prefix}:table/${each.value.schema}/*",
    ]
  }

  statement {
    sid     = "ListBuckets"
    actions = ["s3:ListBucket", "s3:GetBucketLocation", "s3:ListBucketMultipartUploads"]
    resources = [
      aws_s3_bucket.lake["raw"].arn,
      aws_s3_bucket.lake["clean"].arn,
      aws_s3_bucket.lake["athena-results"].arn,
    ]
  }

  # Read the data behind the sources
  statement {
    sid     = "ReadSourceData"
    actions = ["s3:GetObject"]
    resources = [
      "${aws_s3_bucket.lake["clean"].arn}/hourly_transport/*",
      "${aws_s3_bucket.lake["raw"].arn}/traffic_index_daily/*",
      "${aws_s3_bucket.lake["raw"].arn}/traffic_index_hourly/*",
    ]
  }

  # Write its own tables (s3_data_dir/<schema>/...) and query results
  statement {
    sid = "WriteOwnTablesAndResults"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
      "s3:DeleteObject",
      "s3:AbortMultipartUpload",
      "s3:ListMultipartUploadParts",
    ]
    resources = [
      "${aws_s3_bucket.lake["clean"].arn}/dbt/${each.value.schema}/*",
      "${aws_s3_bucket.lake["athena-results"].arn}/*",
    ]
  }

  # Email me when a dbt run fails
  statement {
    sid       = "PublishAlerts"
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.alerts.arn]
  }
}

resource "aws_iam_role_policy" "gha_dbt" {
  for_each = local.dbt_roles
  name     = "imdp-gha-dbt-${each.key}"
  role     = aws_iam_role.gha_dbt[each.key].id
  policy   = data.aws_iam_policy_document.gha_dbt[each.key].json
}
