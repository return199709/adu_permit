"""Blob storage for uploads and drawing sets: a folder under DATA_DIR, or an S3-compatible bucket (Cloudflare R2)."""
import os, shutil
from pathlib import Path
from . import config

_s3 = None


def _client():
    global _s3
    if _s3 is None:
        import boto3  # only needed when S3_BUCKET is set
        _s3 = boto3.client('s3', endpoint_url=config.S3_ENDPOINT or None, aws_access_key_id=config.S3_ACCESS_KEY,
                           aws_secret_access_key=config.S3_SECRET_KEY, region_name=config.S3_REGION)
    return _s3


def _local(key):
    p = (config.DATA_DIR / 'blobs' / key).resolve()
    if not str(p).startswith(str((config.DATA_DIR / 'blobs').resolve())): raise ValueError('bad key')
    return p


def put(key, src_path):
    if config.S3_BUCKET:
        _client().upload_file(str(src_path), config.S3_BUCKET, key)
    else:
        dst = _local(key); dst.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(src_path, dst)
    return key


def put_bytes(key, data: bytes):
    if config.S3_BUCKET:
        _client().put_object(Bucket=config.S3_BUCKET, Key=key, Body=data)
    else:
        dst = _local(key); dst.parent.mkdir(parents=True, exist_ok=True); dst.write_bytes(data)
    return key


def fetch(key, dst_path):
    """Copy a blob to a local path (the worker and the extractor need real files)."""
    Path(dst_path).parent.mkdir(parents=True, exist_ok=True)
    if config.S3_BUCKET: _client().download_file(config.S3_BUCKET, key, str(dst_path))
    else: shutil.copyfile(_local(key), dst_path)
    return dst_path


def open_stream(key):
    if config.S3_BUCKET:
        return _client().get_object(Bucket=config.S3_BUCKET, Key=key)['Body']
    return open(_local(key), 'rb')


def exists(key):
    if config.S3_BUCKET:
        try: _client().head_object(Bucket=config.S3_BUCKET, Key=key); return True
        except Exception: return False
    return _local(key).exists()
