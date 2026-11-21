import os

import boto3
from botocore.config import Config

BUCKET = os.environ.get("S3_BUCKET", "hh-lake")
CSV_KEY = os.environ.get("CSV_KEY", "raw/it_vacancies_2024.csv")
ENDPOINT = os.environ.get("S3_ENDPOINT", "http://127.0.0.1:9000")
ACCESS_KEY = os.environ.get("S3_ACCESS_KEY", "rustfsadmin")
SECRET_KEY = os.environ.get("S3_SECRET_KEY", "rustfsadmin")


def client():
    return boto3.client(
        "s3",
        endpoint_url=ENDPOINT,
        aws_access_key_id=ACCESS_KEY,
        aws_secret_access_key=SECRET_KEY,
        region_name="us-east-1",
        config=Config(retries={"max_attempts": 5, "mode": "standard"}),
    )
