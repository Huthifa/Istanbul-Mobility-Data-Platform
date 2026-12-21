# Raw tables in the Glue catalog, so Athena can query the raw bucket.
# Partition projection: Athena works out the partition folders from a pattern,
# so new months / fetch dates appear without ALTER TABLE ADD PARTITION.

locals {
  raw_bucket = aws_s3_bucket.lake["raw"].bucket

  # Same order as the CSV header
  transport_raw_columns = [
    "transition_date", "transition_hour", "transport_type_id", "road_type", "line",
    "transfer_type", "number_of_passage", "number_of_passenger", "product_kind",
    "transaction_type_desc", "town", "line_name", "station_poi_desc_cd",
  ]

  traffic_datasets = toset(["traffic_index_hourly", "traffic_index_daily"])
}

# Raw transport: gzipped CSV, one folder per month, every column as a string (raw = as-is)
resource "aws_glue_catalog_table" "raw_hourly_transport" {
  name          = "raw_hourly_transport"
  database_name = aws_glue_catalog_database.imdp.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    "classification"            = "csv"
    "skip.header.line.count"    = "1"
    "projection.enabled"        = "true"
    "projection.year.type"      = "integer"
    "projection.year.range"     = "2020,2030"
    "projection.month.type"     = "integer"
    "projection.month.range"    = "1,12"
    "projection.month.digits"   = "2"
    "storage.location.template" = "s3://${local.raw_bucket}/hourly_transport/year=$${year}/month=$${month}/"
  }

  partition_keys {
    name = "year"
    type = "string"
  }

  partition_keys {
    name = "month"
    type = "string"
  }

  storage_descriptor {
    location      = "s3://${local.raw_bucket}/hourly_transport/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"

    ser_de_info {
      serialization_library = "org.apache.hadoop.hive.serde2.OpenCSVSerde"
      parameters = {
        "separatorChar" = ","
        "quoteChar"     = "\""
      }
    }

    dynamic "columns" {
      for_each = local.transport_raw_columns
      content {
        name = columns.value
        type = "string"
      }
    }
  }
}

# Raw traffic index: one JSON object per line, one folder per fetch date
resource "aws_glue_catalog_table" "raw_traffic" {
  for_each      = local.traffic_datasets
  name          = "raw_${each.key}"
  database_name = aws_glue_catalog_database.imdp.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    "classification"                      = "json"
    "projection.enabled"                  = "true"
    "projection.fetch_date.type"          = "date"
    "projection.fetch_date.format"        = "yyyy-MM-dd"
    "projection.fetch_date.range"         = "2026-12-01,NOW"
    "projection.fetch_date.interval"      = "1"
    "projection.fetch_date.interval.unit" = "DAYS"
    "storage.location.template"           = "s3://${local.raw_bucket}/${each.key}/fetch_date=$${fetch_date}/"
  }

  partition_keys {
    name = "fetch_date"
    type = "string"
  }

  storage_descriptor {
    location      = "s3://${local.raw_bucket}/${each.key}/"
    input_format  = "org.apache.hadoop.mapred.TextInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat"

    ser_de_info {
      serialization_library = "org.openx.data.jsonserde.JsonSerDe"
    }

    columns {
      name = "trafficindex"
      type = "int"
    }

    columns {
      name = "trafficindexdate"
      type = "string"
    }
  }
}
