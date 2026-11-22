"""Бонус: один раз переложить CSV из S3 в Parquet (ZSTD) рядом, в curated/"""
import os
import time

from hhmr import s3
from hhmr.duck import CSV_SOURCE, PARQUET_KEY, connect

os.environ.setdefault("NO_PROXY", "*")
t0 = time.perf_counter()
con = connect()
src = CSV_SOURCE.format(bucket=s3.BUCKET, key=s3.CSV_KEY)
dst = f"s3://{s3.BUCKET}/{PARQUET_KEY}"
con.sql(f"COPY (SELECT * FROM {src}) TO '{dst}' (FORMAT parquet, COMPRESSION zstd)")
size = s3.client().head_object(Bucket=s3.BUCKET, Key=PARQUET_KEY)["ContentLength"]
print(f"{dst}: {size} bytes, {time.perf_counter() - t0:.1f} s")
print(con.sql(f"SELECT count(*) AS rows FROM read_parquet('{dst}')"))
