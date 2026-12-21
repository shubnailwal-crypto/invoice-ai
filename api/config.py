"""Runtime settings. Values come from environment variables; see .env.example.

Real values belong in .env (gitignored). This module never holds secrets.
"""

import os

# Part of the Step 11 cache key. Bump it whenever extraction logic changes, so old cached results are not reused.
PIPELINE_VERSION = "1"


def database_url() -> str:
    return os.environ["DATABASE_URL"]


def redis_url() -> str:
    return os.environ.get("REDIS_URL", "redis://localhost:6379")


def s3_bucket() -> str:
    return os.environ["S3_BUCKET"]


def s3_endpoint_url() -> str | None:
    """Set to the MinIO URL locally. Leave empty in AWS so boto3 uses the regional S3 endpoint."""
    return os.environ.get("S3_ENDPOINT_URL") or None


def aws_region() -> str:
    return os.environ.get("AWS_REGION", "us-east-1")
