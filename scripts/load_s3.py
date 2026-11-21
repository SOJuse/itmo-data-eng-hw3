"""Кладёт CSV вакансий в s3://hh-lake/raw/ (как в ДЗ2), если его там ещё нет"""
import os
import time
from pathlib import Path

from boto3.s3.transfer import TransferConfig

from hhmr import s3

os.environ.setdefault("NO_PROXY", "*")
cli = s3.client()
if s3.BUCKET not in [b["Name"] for b in cli.list_buckets()["Buckets"]]:
    cli.create_bucket(Bucket=s3.BUCKET)
    print(f"bucket {s3.BUCKET} created")

csv_path = Path(os.environ.get("DATA_DIR", "data")) / "it_vacancies_2024.csv"
try:
    head = cli.head_object(Bucket=s3.BUCKET, Key=s3.CSV_KEY)
    print(f"s3://{s3.BUCKET}/{s3.CSV_KEY} already there, {head['ContentLength']} bytes")
except cli.exceptions.ClientError:
    t0 = time.perf_counter()
    cfg = TransferConfig(multipart_threshold=64 * 2**20, multipart_chunksize=64 * 2**20)
    cli.upload_file(str(csv_path), s3.BUCKET, s3.CSV_KEY, Config=cfg)
    print(f"put s3://{s3.BUCKET}/{s3.CSV_KEY} {csv_path.stat().st_size} bytes in {time.perf_counter() - t0:.1f} s")

for page in cli.get_paginator("list_objects_v2").paginate(Bucket=s3.BUCKET):
    for o in page.get("Contents", []):
        print(f"{o['Size']:>12}  {o['LastModified']:%Y-%m-%d %H:%M}  {o['Key']}")
