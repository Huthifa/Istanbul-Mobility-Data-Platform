# imdp-convert: when a raw transport month lands in S3, convert it to Parquet in clean via Athena.
# (Replaces the old imdp-ingest Lambda, which couldn't reach İBB from AWS.)

data "archive_file" "convert" {
  type             = "zip"
  source_file      = "${path.module}/../convert/handler.py"
  output_path      = "${path.module}/build/convert.zip"
  output_file_mode = "0644"
}

resource "aws_cloudwatch_log_group" "convert" {
  name              = "/aws/lambda/imdp-convert"
  retention_in_days = 14
}

resource "aws_iam_role" "convert" {
  name = "imdp-convert"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

data "aws_iam_policy_document" "convert" {
  statement {
    sid       = "WriteOwnLogs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.convert.arn}:*"]
  }

  statement {
    sid       = "RunQueriesInOwnWorkgroup"
    actions   = ["athena:StartQueryExecution", "athena:GetQueryExecution"]
    resources = [aws_athena_workgroup.imdp.arn]
  }

  # Athena reads the table definitions and registers new clean partitions in Glue
  statement {
    sid = "GlueCatalog"
    actions = [
      "glue:GetDatabase",
      "glue:GetTable",
      "glue:GetPartition",
      "glue:GetPartitions",
      "glue:BatchGetPartition",
      "glue:CreatePartition",
      "glue:BatchCreatePartition",
    ]
    resources = [
      "arn:aws:glue:eu-north-1:${local.account_id}:catalog",
      aws_glue_catalog_database.imdp.arn,
      aws_glue_catalog_table.raw_hourly_transport.arn,
      aws_glue_catalog_table.clean_hourly_transport.arn,
    ]
  }

  # Athena runs the query with the Lambda's permissions: read raw...
  statement {
    sid       = "ListRawAndCleanAndResults"
    actions   = ["s3:ListBucket", "s3:GetBucketLocation", "s3:ListBucketMultipartUploads"]
    resources = [for b in ["raw", "clean", "athena-results"] : aws_s3_bucket.lake[b].arn]
  }

  statement {
    sid       = "ReadRawTransport"
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.lake["raw"].arn}/hourly_transport/*"]
  }

  # ...write (and replace) clean, and write query results
  statement {
    sid = "WriteCleanAndResults"
    actions = [
      "s3:GetObject",
      "s3:PutObject",
      "s3:DeleteObject",
      "s3:AbortMultipartUpload",
      "s3:ListMultipartUploadParts",
    ]
    resources = [
      "${aws_s3_bucket.lake["clean"].arn}/hourly_transport/*",
      "${aws_s3_bucket.lake["athena-results"].arn}/*",
    ]
  }
}

resource "aws_iam_role_policy" "convert" {
  name   = "imdp-convert"
  role   = aws_iam_role.convert.id
  policy = data.aws_iam_policy_document.convert.json
}

resource "aws_lambda_function" "convert" {
  function_name    = "imdp-convert"
  role             = aws_iam_role.convert.arn
  runtime          = "python3.13"
  architectures    = ["arm64"]
  handler          = "handler.lambda_handler"
  filename         = data.archive_file.convert.output_path
  source_code_hash = data.archive_file.convert.output_base64sha256
  timeout          = 900 # waits for the Athena query; a month takes ~1-2 min
  memory_size      = 512 # account limit; the Lambda only waits, Athena does the work

  environment {
    variables = {
      CLEAN_BUCKET     = aws_s3_bucket.lake["clean"].bucket
      ATHENA_WORKGROUP = aws_athena_workgroup.imdp.name
    }
  }

  depends_on = [aws_cloudwatch_log_group.convert]
}

# Let the raw bucket invoke the Lambda...
resource "aws_lambda_permission" "raw_bucket_invokes_convert" {
  statement_id   = "AllowRawBucketInvoke"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.convert.function_name
  principal      = "s3.amazonaws.com"
  source_arn     = aws_s3_bucket.lake["raw"].arn
  source_account = local.account_id
}

# ...whenever a new transport month (data.csv.gz) lands
resource "aws_s3_bucket_notification" "raw" {
  bucket = aws_s3_bucket.lake["raw"].id

  lambda_function {
    lambda_function_arn = aws_lambda_function.convert.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "hourly_transport/"
    filter_suffix       = ".csv.gz"
  }

  depends_on = [aws_lambda_permission.raw_bucket_invokes_convert]
}
