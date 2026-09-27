from functools import lru_cache

from app.core.config import StorageProvider, get_settings
from app.integrations.storage.adapters import LocalStorage, S3Storage
from app.integrations.storage.base import ObjectStorage


@lru_cache
def get_storage() -> ObjectStorage:
    settings = get_settings()
    if settings.storage_provider is StorageProvider.S3:
        return S3Storage(
            settings.s3_bucket_private,
            endpoint_url=settings.s3_endpoint_url,
            region=settings.s3_region,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
        )
    return LocalStorage(settings.storage_local_dir)
