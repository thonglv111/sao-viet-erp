"""Auth routes: login + refresh + logout + current-user.

Thin HTTP shell over AuthService / RefreshTokenService. The refresh token lives in an
httpOnly cookie (spec-03): the access token is returned in the body, the refresh token is
set/rotated/cleared as a cookie scoped to this router's path.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from sqlalchemy.orm import Session

from ..services.nhat_ky_thao_tac import ghi_thao_tac
from .. import gioi_han_dang_nhap
from ..config import settings
from ..db import get_db
from ..phan_he import CHU_BAT, tat
from ..deps import (
    FILE_COOKIE,
    FILE_COOKIE_PATH,
    CurrentUser,
    get_auth_service,
    get_authorization_service,
    get_profile_service,
    get_refresh_service,
    get_audit_repository,
    get_refresh_token_repository,
)
from ..repositories.audit_repo import AuditLogRepository
from ..repositories.refresh_token_repo import RefreshTokenRepository
from ..schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    PermissionsOut,
    ProfileOut,
    TokenResponse,
    UserOut,
)
from ..security import create_access_token, create_file_token
from ..services.auth_service import AuthError, AuthService, PasswordChangeError
from ..services.duyet.may import phan_he_tat_cho_man
from ..services.profile_service import ProfileService
from ..services.rbac_service import AuthorizationService
from ..services.refresh_service import RefreshError, RefreshTokenService

router = APIRouter(prefix="/api/auth", tags=["auth"])

# The refresh cookie is scoped to /api/auth so it is only ever sent to these endpoints.
REFRESH_COOKIE = "refresh_token"
COOKIE_PATH = "/api/auth"


def _set_refresh_cookie(response: Response, raw: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=raw,
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.is_production,  # HTTPS-only in production
        samesite="lax",
        path=COOKIE_PATH,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH)


def _set_file_cookie(response: Response, user) -> None:
    """Cookie cho `<img src>` đọc /api/files (không gắn được header Bearer).

    Cùng vòng đời với refresh cookie để ảnh không chết giữa phiên; `tv` bên trong khiến
    đổi-mật-khẩu / logout-all giết luôn nó.
    """
    response.set_cookie(
        key=FILE_COOKIE,
        value=create_file_token(subject=str(user.id), token_version=user.token_version),
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path=FILE_COOKIE_PATH,
    )


def _clear_file_cookie(response: Response) -> None:
    response.delete_cookie(FILE_COOKIE, path=FILE_COOKIE_PATH)


def _issue_access(user) -> str:
    return create_access_token(subject=str(user.id), token_version=user.token_version)


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    auth: Annotated[AuthService, Depends(get_auth_service)],
    refresh: Annotated[RefreshTokenService, Depends(get_refresh_service)],
    audit: Annotated[AuditLogRepository, Depends(get_audit_repository)],
) -> TokenResponse:
    # Chặn TRƯỚC bcrypt: đã sai quá nhiều thì không tốn 0,3–0,4 giây CPU cho lượt dò tiếp theo.
    ip = gioi_han_dang_nhap.ip_cua(request)
    phut = gioi_han_dang_nhap.phut_con_bi_chan(payload.username, ip)
    if phut is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=gioi_han_dang_nhap.thong_bao(phut),
        )
    try:
        token, user = auth.login(payload.username, payload.password)
    except AuthError:
        gioi_han_dang_nhap.ghi_sai(payload.username, ip)
        # Nhật ký PHẢI có cả lần hỏng: một màn tên "audit trail" mà không biết ai đã thử vào hệ
        # thống thì không dùng được để truy. `actor_user_id` rỗng vì chưa xác thực được ai —
        # tên gõ vào nằm ở `detail`, đúng chất "người tự xưng", không phải danh tính.
        audit.create(
            actor_user_id=None, action="dang_nhap_that_bai", target="auth",
            detail=f"tên đăng nhập: {payload.username}",
        )
        # Generic message — never reveal whether the username exists (spec-0001).
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tên đăng nhập hoặc mật khẩu không đúng",
        ) from None
    gioi_han_dang_nhap.xoa_dem_ten(payload.username)
    audit.create(actor_user_id=user.id, action="dang_nhap", target=f"user:{user.id}", detail="")
    _set_refresh_cookie(response, refresh.issue(user, user_agent=request.headers.get("user-agent")))
    _set_file_cookie(response, user)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(
    request: Request,
    response: Response,
    refresh: Annotated[RefreshTokenService, Depends(get_refresh_service)],
) -> TokenResponse:
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        new_raw, user = refresh.rotate(raw, user_agent=request.headers.get("user-agent"))
    except RefreshError:
        _clear_refresh_cookie(response)
        _clear_file_cookie(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid session"
        ) from None
    _set_refresh_cookie(response, new_raw)
    _set_file_cookie(response, user)
    return TokenResponse(access_token=_issue_access(user), user=UserOut.model_validate(user))


@router.post("/logout", response_class=Response)
def logout(
    request: Request,
    refresh: Annotated[RefreshTokenService, Depends(get_refresh_service)],
    audit: Annotated[AuditLogRepository, Depends(get_audit_repository)],
) -> Response:
    # Idempotent: revoke the presented refresh token (if any) and clear the cookie.
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        uid = refresh.revoke(raw)
        # CHỈ ghi khi thật sự thu hồi được một phiên sống: bấm Đăng xuất hai lần, hay cookie cũ
        # của phiên đã hết hạn, không đáng một dòng nhật ký.
        if uid is not None:
            audit.create(actor_user_id=uid, action="dang_xuat", target=f"user:{uid}", detail="")
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response)
    _clear_file_cookie(response)
    return response


@router.get("/me", response_model=ProfileOut)
def me(
    current_user: CurrentUser,
    profiles: Annotated[ProfileService, Depends(get_profile_service)],
) -> ProfileOut:
    # Enriched profile (department/role names + created_at) for the account panel (spec-04).
    return ProfileOut.model_validate(profiles.get_profile(current_user))


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT, response_class=Response)
def change_password(
    payload: ChangePasswordRequest,
    current_user: CurrentUser,
    auth: Annotated[AuthService, Depends(get_auth_service)],
    refresh_tokens: Annotated[RefreshTokenRepository, Depends(get_refresh_token_repository)],
) -> Response:
    """Self-service password change (spec-04). Verifies the current password, stores the new
    hash + bumps token_version (kills access tokens), and revokes every refresh token so all
    sessions end. The frontend then returns to Login. Cookie clearing is handled client-side
    by the forced re-login; we also clear it here for good measure."""
    try:
        auth.change_password(current_user, payload.current_password, payload.new_password)
    except PasswordChangeError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from None
    refresh_tokens.revoke_all_for_user(current_user.id)
    ghi_thao_tac(refresh_tokens.db, current_user, "doi_mat_khau", f"user:{current_user.id}",
                 "Tự đổi mật khẩu của mình", commit=True)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response)
    _clear_file_cookie(response)
    return response


@router.get("/permissions", response_model=PermissionsOut)
def my_permissions(
    current_user: CurrentUser,
    authz: Annotated[AuthorizationService, Depends(get_authorization_service)],
    db: Annotated[Session, Depends(get_db)],
) -> PermissionsOut:
    return PermissionsOut(
        modules=authz.readable_modules(current_user),
        permissions=authz.capabilities(current_user),
        phan_he_tat=phan_he_tat_cho_man(db),
        chu_bat=not tat(CHU_BAT),
    )
