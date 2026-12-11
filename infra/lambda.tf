# Zip handler.py so Lambda can run it
data "archive_file" "ingest" {
  type        = "zip"
  source_file = "${path.module}/../ingest/handler.py"
  output_path = "${path.module}/build/ingest.zip"
}

# Where the Lambda's logs go; deleted after 14 days
resource "aws_cloudwatch_log_group" "ingest" {
  name              = "/aws/lambda/imdp-ingest"
  retention_in_days = 14
}

# The identity the Lambda runs as
resource "aws_iam_role" "ingest" {
  name = "imdp-ingest"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

# What that identity is allowed to do: raw bucket and its own logs, nothing else
data "aws_iam_policy_document" "ingest" {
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

  statement {
    sid = "WriteOwnLogs"
    actions = [
      "logs:CreateLogStream",
      "logs:PutLogEvents",
    ]
    resources = ["${aws_cloudwatch_log_group.ingest.arn}:*"]
  }
}

resource "aws_iam_role_policy" "ingest" {
  name   = "imdp-ingest"
  role   = aws_iam_role.ingest.id
  policy = data.aws_iam_policy_document.ingest.json
}

# The function itself
resource "aws_lambda_function" "ingest" {
  function_name    = "imdp-ingest"
  role             = aws_iam_role.ingest.arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "handler.lambda_handler"
  filename         = data.archive_file.ingest.output_path
  source_code_hash = data.archive_file.ingest.output_base64sha256
  timeout          = 900
  memory_size      = 512

  ephemeral_storage {
    size = 2048
  }

  environment {
    variables = {
      RAW_BUCKET = aws_s3_bucket.lake["raw"].bucket
    }
  }

  depends_on = [aws_cloudwatch_log_group.ingest]
}