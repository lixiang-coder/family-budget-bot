import logging
from pathlib import Path

import boto3

logger = logging.getLogger(__name__)


def build_s3_key(source: str, file_name: str) -> str:
    """Builds the key of a statement. A new download with the same name replaces the old one."""
    return f"source={source}/{file_name}"


def upload_file_to_s3(
    path: Path, bucket: str, s3_key: str, metadata: dict[str, str]
) -> None:
    """Uploads a local file unchanged, with object metadata.

    Raises:
        boto3.exceptions.S3UploadFailedError: If the upload fails.
    """
    try:
        boto3.client("s3").upload_file(
            str(path), bucket, s3_key, ExtraArgs={"Metadata": metadata}
        )
    except boto3.exceptions.S3UploadFailedError as e:
        logger.error(f"Failed to upload '{path.name}' to '{bucket}/{s3_key}': {e}")
        raise
