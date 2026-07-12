"""MinIO/S3 object storage client."""

import boto3
from botocore.config import Config
from app.config import settings


def get_minio_client():
    endpoint = settings.MINIO_ENDPOINT
    if not endpoint.startswith(("http://", "https://")):
        endpoint = f"http://{endpoint}"
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=settings.MINIO_ACCESS_KEY,
        aws_secret_access_key=settings.MINIO_SECRET_KEY,
        config=Config(signature_version="s3v4"),
    )


def get_bucket():
    client = get_minio_client()
    try:
        client.head_bucket(Bucket=settings.MINIO_BUCKET)
    except:
        client.create_bucket(Bucket=settings.MINIO_BUCKET)
    return settings.MINIO_BUCKET
