provider "aws" {
  region = "eu-north-1"

  default_tags {
    tags = {
      project = "istanbul-mobility-data"
      owner   = "huthifa"
    }
  }
}

data "aws_caller_identity" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
  buckets    = toset(["raw", "clean", "athena-results"])
}