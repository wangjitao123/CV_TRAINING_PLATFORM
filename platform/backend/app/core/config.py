"""配置：所有环境变量通过 Pydantic Settings 收口，禁止散落 os.getenv。"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 平台
    platform_name: str = "CV训练中台"

    # DB
    database_url: str

    # Redis / Celery
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str
    celery_result_backend: str

    # MinIO
    minio_endpoint: str
    minio_access_key: str
    minio_secret_key: str
    minio_bucket: str = "cv-platform"
    minio_secure: bool = False
    minio_public_endpoint: str = "http://localhost:9000"

    # Label Studio
    ls_url: str = "http://labelstudio:8080"
    ls_public_url: str = "http://localhost:8080"
    ls_api_token: str = ""

    # JWT
    jwt_secret: str = "change-me"
    jwt_alg: str = "HS256"
    jwt_expire_min: int = 1440


settings = Settings()

