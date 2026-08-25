"""JWT 极简实现（Phase 0 占位，可替换成正式 RBAC）。"""
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt

from app.core.config import settings

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def create_token(sub: str) -> str:
    payload = {
        "sub": sub,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_min),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_alg)


def get_current_user(token: str = Depends(oauth2_scheme)) -> str:
    """Phase 0：没有 token 也允许（开发期方便）；线上记得设为强校验。"""
    if not token:
        return "anonymous"
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_alg])
        return payload.get("sub", "anonymous")
    except JWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "无效 token")

