"""MinIO 对象存储封装。"""
from datetime import timedelta
from io import BytesIO
from urllib.parse import urlparse

from minio import Minio
from minio.error import S3Error

from app.core.config import settings


class Storage:
    def __init__(self):
        self.client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
            region="us-east-1",
        )
        self.bucket = settings.minio_bucket

        # 用「对外公开 endpoint」单独建一个 client，专门给浏览器生成预签名 URL。
        # 否则签名 host=minio:9000，浏览器访问 localhost:9000 时签名校验会 403。
        # 必须显式指定 region，否则 minio-py 会用 public host 发探测请求（容器内连不通 localhost）。
        self._public_client = self.client
        if settings.minio_public_endpoint:
            parsed = urlparse(settings.minio_public_endpoint)
            if parsed.netloc:
                self._public_client = Minio(
                    parsed.netloc,
                    access_key=settings.minio_access_key,
                    secret_key=settings.minio_secret_key,
                    secure=(parsed.scheme == "https"),
                    region="us-east-1",
                )

        self._ensure_bucket()

    def _ensure_bucket(self):
        try:
            if not self.client.bucket_exists(self.bucket):
                self.client.make_bucket(self.bucket)
        except S3Error as e:
            print(f"⚠️ MinIO bucket 初始化失败: {e}")

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        self.client.put_object(
            self.bucket, key, BytesIO(data), length=len(data),
            content_type=content_type,
        )
        return key

    def put_file(self, key: str, file_path: str, content_type: str = "application/octet-stream") -> str:
        self.client.fput_object(self.bucket, key, file_path, content_type=content_type)
        return key

    def get_bytes(self, key: str) -> bytes:
        resp = self.client.get_object(self.bucket, key)
        try:
            return resp.read()
        finally:
            resp.close(); resp.release_conn()

    def remove(self, key: str):
        self.client.remove_object(self.bucket, key)

    def presigned_get(self, key: str, expires_seconds: int = 3600) -> str:
        """生成带签名的 GET URL，浏览器可直接访问。

        用 public endpoint 客户端来签名，保证签名里的 host 与浏览器实际请求的 host 一致，
        避免 SignatureDoesNotMatch (403)。
        """
        return self._public_client.presigned_get_object(
            self.bucket, key, expires=timedelta(seconds=expires_seconds)
        )


storage = Storage()

