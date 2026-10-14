"""Authentication, user administration and role/permission configuration."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..audit import log_action
from ..database import get_db
from ..deps import get_client_ip, get_current_user, require_permission
from ..errors import AuthError, NotFoundError, PermissionDenied, ValidationError
from ..models import ROLE_ADMIN, ROLE_VISITOR, User
from ..permissions import (
    ALL_PERMISSIONS,
    DEFAULT_MATRIX,
    PERMISSION_CATALOG,
    PERM_ROLE_MANAGE,
    PERM_USER_MANAGE,
    invalidate_cache,
    load_matrix,
)
from ..schemas import (
    LoginRequest,
    Page,
    PasswordChange,
    PermissionItem,
    RegisterRequest,
    RolePermissionOut,
    RolePermissionUpdate,
    TokenOut,
    UserCreate,
    UserOut,
    UserUpdate,
)
from ..security import create_access_token, hash_password, verify_password
from ..models import RolePermission

router = APIRouter(tags=["认证与用户"])


@router.post("/auth/register", response_model=TokenOut, summary="注册账号")
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.username == payload.username)):
        raise ValidationError("用户名已存在")
    if db.scalar(select(User).where(User.email == payload.email)):
        raise ValidationError("邮箱已被注册")
    total_users = db.scalar(select(func.count()).select_from(User)) or 0
    role = payload.role
    if role == ROLE_ADMIN and total_users > 0:
        raise PermissionDenied("管理员账号只能由现有管理员创建")
    if total_users == 0:
        role = ROLE_ADMIN
    user = User(
        username=payload.username,
        email=payload.email,
        phone=payload.phone,
        full_name=payload.full_name,
        department=payload.department,
        role=role,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()
    log_action(db, user=user, action="user.register", entity="user", entity_id=user.id, ip=get_client_ip(request))
    db.commit()
    db.refresh(user)
    token, expires_in = create_access_token(user.username, user.role, user.id)
    return TokenOut(access_token=token, expires_in=expires_in, user=UserOut.model_validate(user))


@router.post("/auth/login", response_model=TokenOut, summary="登录")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == payload.username))
    if not user or not verify_password(payload.password, user.password_hash):
        raise AuthError("用户名或密码不正确")
    if not user.is_active:
        raise AuthError("账号已被停用，请联系管理员")
    user.last_login_at = dt.datetime.now()
    log_action(db, user=user, action="user.login", entity="user", entity_id=user.id, ip=get_client_ip(request))
    db.commit()
    db.refresh(user)
    token, expires_in = create_access_token(user.username, user.role, user.id)
    return TokenOut(access_token=token, expires_in=expires_in, user=UserOut.model_validate(user))


@router.get("/auth/me", response_model=UserOut, summary="当前登录用户")
def me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)


@router.post("/auth/password", summary="修改本人密码")
def change_password(payload: PasswordChange, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(payload.old_password, user.password_hash):
        raise ValidationError("原密码不正确")
    user.password_hash = hash_password(payload.new_password)
    log_action(db, user=user, action="user.change_password", entity="user", entity_id=user.id)
    db.commit()
    return {"ok": True}


@router.get("/users", response_model=Page[UserOut], summary="用户列表")
def list_users(
    keyword: str | None = None,
    role: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=200),
    _: User = Depends(require_permission(PERM_USER_MANAGE)),
    db: Session = Depends(get_db),
):
    stmt = select(User)
    if keyword:
        like = "%" + keyword + "%"
        stmt = stmt.where(User.username.like(like) | User.full_name.like(like) | User.email.like(like))
    if role:
        stmt = stmt.where(User.role == role)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.order_by(User.id).offset((page - 1) * size).limit(size)).all()
    return Page[UserOut](items=[UserOut.model_validate(u) for u in items], total=int(total), page=page, size=size)


@router.post("/users", response_model=UserOut, status_code=201, summary="新增用户")
def create_user(
    payload: UserCreate,
    request: Request,
    admin: User = Depends(require_permission(PERM_USER_MANAGE)),
    db: Session = Depends(get_db),
):
    if db.scalar(select(User).where(User.username == payload.username)):
        raise ValidationError("用户名已存在")
    if db.scalar(select(User).where(User.email == payload.email)):
        raise ValidationError("邮箱已被注册")
    user = User(
        username=payload.username,
        email=payload.email,
        phone=payload.phone,
        full_name=payload.full_name,
        department=payload.department,
        role=payload.role,
        is_active=payload.is_active,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()
    log_action(db, user=admin, action="user.create", entity="user", entity_id=user.id, detail=payload.role, ip=get_client_ip(request))
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.patch("/users/{user_id}", response_model=UserOut, summary="修改用户")
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    admin: User = Depends(require_permission(PERM_USER_MANAGE)),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise NotFoundError("用户不存在")
    data = payload.model_dump(exclude_unset=True)
    if user.id == admin.id and data.get("is_active") is False:
        raise ValidationError("不能停用当前登录的管理员账号")
    for field, value in data.items():
        setattr(user, field, value)
    log_action(db, user=admin, action="user.update", entity="user", entity_id=user.id, detail=str(data), ip=get_client_ip(request))
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.post("/users/{user_id}/reset-password", summary="重置用户密码")
def reset_password(
    user_id: int,
    request: Request,
    new_password: str = Query(..., min_length=6, max_length=128),
    admin: User = Depends(require_permission(PERM_USER_MANAGE)),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise NotFoundError("用户不存在")
    user.password_hash = hash_password(new_password)
    log_action(db, user=admin, action="user.reset_password", entity="user", entity_id=user.id, ip=get_client_ip(request))
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------
# role permissions
# --------------------------------------------------------------------------
def _catalog() -> list[PermissionItem]:
    return [PermissionItem(**item) for item in PERMISSION_CATALOG]


@router.get("/permissions", response_model=list[RolePermissionOut], summary="角色权限矩阵")
def permission_matrix(
    _: User = Depends(require_permission(PERM_ROLE_MANAGE)),
    db: Session = Depends(get_db),
):
    matrix = load_matrix(db)
    return [
        RolePermissionOut(role=role, permissions=matrix.get(role, {}), items=_catalog())
        for role in ("admin", "employee", "visitor")
    ]


@router.put("/permissions/{role}", response_model=RolePermissionOut, summary="更新角色权限")
def update_permissions(
    role: str,
    payload: RolePermissionUpdate,
    request: Request,
    admin: User = Depends(require_permission(PERM_ROLE_MANAGE)),
    db: Session = Depends(get_db),
):
    if role not in DEFAULT_MATRIX:
        raise ValidationError("未知角色：" + role)
    for code, allowed in payload.permissions.items():
        if code not in ALL_PERMISSIONS:
            continue
        row = db.scalar(select(RolePermission).where(RolePermission.role == role, RolePermission.permission == code))
        if row:
            row.allowed = bool(allowed)
        else:
            db.add(RolePermission(role=role, permission=code, allowed=bool(allowed)))
    log_action(db, user=admin, action="permission.update", entity="role", entity_id=role, detail=str(payload.permissions), ip=get_client_ip(request))
    db.commit()
    invalidate_cache()
    matrix = load_matrix(db)
    return RolePermissionOut(role=role, permissions=matrix.get(role, {}), items=_catalog())
