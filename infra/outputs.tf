output "buckets" {
  value = { for k, b in aws_s3_bucket.lake : k => b.bucket }
}

output "athena_workgroup" {
  value = aws_athena_workgroup.imdp.name
}