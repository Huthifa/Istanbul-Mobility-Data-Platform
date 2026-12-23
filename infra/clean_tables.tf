# Clean transport table: typed Parquet, one folder per month.
# Written only by Athena INSERT INTO (from the imdp-convert Lambda), which registers
# each new partition itself, so no partition projection is needed here.

locals {
  clean_bucket = aws_s3_bucket.lake["clean"].bucket

  clean_transport_columns = [
    { name = "transition_date", type = "date" },
    { name = "transition_hour", type = "tinyint" },
    { name = "transport_type_id", type = "tinyint" },
    { name = "line", type = "string" },
    { name = "line_name", type = "string" },
    { name = "transfer_type", type = "string" },
    { name = "number_of_passage", type = "bigint" },
    { name = "number_of_passenger", type = "bigint" },
    { name = "product_kind", type = "string" },
    { name = "transaction_type_desc", type = "string" },
    { name = "town", type = "string" },
    { name = "station_poi_desc_cd", type = "string" },
  ]
}

resource "aws_glue_catalog_table" "clean_hourly_transport" {
  name          = "clean_hourly_transport"
  database_name = aws_glue_catalog_database.imdp.name
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    "classification"      = "parquet"
    "parquet.compression" = "SNAPPY"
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
    location      = "s3://${local.clean_bucket}/hourly_transport/"
    input_format  = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat"

    ser_de_info {
      serialization_library = "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"
    }

    dynamic "columns" {
      for_each = local.clean_transport_columns
      content {
        name = columns.value.name
        type = columns.value.type
      }
    }
  }
}
