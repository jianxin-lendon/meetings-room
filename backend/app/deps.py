"""FastAPI dependencies: authentication, authorisation, request metadata."""
from __future__ import annotations

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_db
from .errors import AuthError, PermissionDenied
from .models import User
from .permissions import has_permission
from .security import decode_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise AuthError("未登录或缺少访问令牌")
    try:
        payload = decode_token(credentials.credentials)
    except Exception as exc:
        raise AuthError("登录状态已失效，请重新登录") from exc
    user_id = payload.get("uid")
    user = db.get(User, user_id) if user_id else None
    if not user:
        raise AuthError("用户不存在")
    if not user.is_active:
        raise AuthError("账号已被停用，请联系管理员")
    return user


def require_permission(permission: str):
    """Build a dependency that enforces one permission code for the caller role."""

    def _checker(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        if not has_permission(db, user.role, permission):
            raise PermissionDenied("当前角色（" + user.role + "）没有权限：" + permission)
        return user

    return _checker


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise PermissionDenied("仅管理员可以执行该操作")
    return user
