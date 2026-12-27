# CI/CD roles for GitHub Actions (OIDC, no stored keys).
#   imdp-gha-plan   - pull requests: read-only, runs terraform plan
#   imdp-gha-deploy - only jobs in the "production" environment (restricted to main): runs terraform apply
# The OIDC provider is looked up in github_ingest.tf (data.aws_iam_openid_connect_provider.github).

locals {
  # GitHub's sub claim includes immutable IDs: owner Huthifa = 29282784, repo = 1485004484
  github_repo_sub = "repo:Huthifa@29282784/Istanbul-Mobility-Data-Platform@1485004484"
}

# ---------------------------------------------------------------- plan role (pull requests)

data "aws_iam_policy_document" "gha_plan_trust" {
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
      values   = ["${local.github_repo_sub}:pull_request"]
    }
  }
}

resource "aws_iam_role" "gha_plan" {
  name               = "imdp-gha-plan"
  assume_role_policy = data.aws_iam_policy_document.gha_plan_trust.json
}

# Read-only everywhere: enough for terraform plan (which runs with -lock=false, so it never writes the state bucket)
resource "aws_iam_role_policy_attachment" "gha_plan_readonly" {
  role       = aws_iam_role.gha_plan.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

# ---------------------------------------------------------------- deploy role (main, production environment)

data "aws_iam_policy_document" "gha_deploy_trust" {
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

    # Only jobs that declare `environment: production`. The environment only allows the main branch,
    # so the scheduled ingest workflow (also on main, but no environment) can't take this role.
    condition {
      test     = "StringEquals"
      variable = "token.actions.githubusercontent.com:sub"
      values   = ["${local.github_repo_sub}:environment:production"]
    }
  }
}

resource "aws_iam_role" "gha_deploy" {
  name               = "imdp-gha-deploy"
  assume_role_policy = data.aws_iam_policy_document.gha_deploy_trust.json
}

# terraform apply creates and changes every kind of resource in this project, including IAM roles
resource "aws_iam_role_policy_attachment" "gha_deploy_admin" {
  role       = aws_iam_role.gha_deploy.name
  policy_arn = "arn:aws:iam::aws:policy/AdministratorAccess"
}

output "gha_plan_role_arn" {
  value = aws_iam_role.gha_plan.arn
}

output "gha_deploy_role_arn" {
  value = aws_iam_role.gha_deploy.arn
}
