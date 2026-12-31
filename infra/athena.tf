resource "aws_glue_catalog_database" "imdp" {
  name = "imdp"
}

resource "aws_athena_workgroup" "imdp" {
  name          = "imdp"
  force_destroy = true

  configuration {
    enforce_workgroup_configuration    = false # dbt must be able to put tables in clean/dbt/ (s3_data_dir); the 10 GB limit still applies
    publish_cloudwatch_metrics_enabled = true
    bytes_scanned_cutoff_per_query     = 10 * 1024 * 1024 * 1024 # 10 GB = at most $0.05 per query

    result_configuration {
      output_location = "s3://${aws_s3_bucket.lake["athena-results"].bucket}/"
      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}