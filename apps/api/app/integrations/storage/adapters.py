from pathlib import Path
from typing import Any

from anyio import to_thread


class LocalStorage:
    """Development storage on disk. Files are only reachable through authenticated API routes."""

    def __init__(self, root: str) -> None:
        self._root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):
            raise ValueError("Invalid storage key")
        return path

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        path = self._path(key)

        def write() -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

        await to_thread.run_sync(write)

    async def get(self, key: str) -> bytes | None:
        path = self._path(key)
        return await to_thread.run_sync(lambda: path.read_bytes() if path.exists() else None)

    async def delete(self, key: str) -> None:
        path = self._path(key)
        await to_thread.run_sync(lambda: path.unlink(missing_ok=True))

    async def signed_url(
        self, key: str, *, expires_seconds: int, download_name: str | None
    ) -> str | None:
        return None


class S3Storage:
    """S3-compatible storage (AWS S3, Cloudflare R2, MinIO). The bucket must not be public."""

    def __init__(
        self,
        bucket: str,
        *,
        endpoint_url: str | None,
        region: str,
        access_key_id: str,
        secret_access_key: str,
        client: Any = None,
    ) -> None:
        import boto3  # noqa: PLC0415 - only needed when S3 is configured

        self._bucket = bucket
        self._client = client or boto3.client(
            "s3",
            endpoint_url=endpoint_url or None,
            region_name=region,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
        )

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        await to_thread.run_sync(
            lambda: self._client.put_object(
                Bucket=self._bucket, Key=key, Body=data, ContentType=content_type
            )
        )

    async def get(self, key: str) -> bytes | None:
        def read() -> bytes | None:
            try:
                response = self._client.get_object(Bucket=self._bucket, Key=key)
            except self._client.exceptions.NoSuchKey:
                return None
            body: bytes = response["Body"].read()
            return body

        return await to_thread.run_sync(read)

    async def delete(self, key: str) -> None:
        await to_thread.run_sync(lambda: self._client.delete_object(Bucket=self._bucket, Key=key))

    async def signed_url(
        self, key: str, *, expires_seconds: int, download_name: str | None
    ) -> str | None:
        params: dict[str, str] = {"Bucket": self._bucket, "Key": key}
        if download_name:
            params["ResponseContentDisposition"] = f'attachment; filename="{download_name}"'
        url: str = await to_thread.run_sync(
            lambda: self._client.generate_presigned_url(
                "get_object", Params=params, ExpiresIn=expires_seconds
            )
        )
        return url
