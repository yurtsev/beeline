from fastapi import APIRouter, HTTPException, Request, Response

from src.api.auth.schemas import LoginBody, LoginResult, SessionInfo
from src.config import cfg
from src.core.auth import AuthService, InvalidCredentialsError, LoginLimitedError
from src.core.workspace import WorkspaceScope

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
async def login(body: LoginBody, request: Request, response: Response) -> LoginResult:
    service: AuthService = request.app.state.auth
    try:
        tokens = await service.login(
            body.username, body.password, request.client.host if request.client else "unknown"
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(401, "Неверный логин или пароль") from exc
    except LoginLimitedError as exc:
        raise HTTPException(429, "Слишком много попыток. Попробуйте позже") from exc
    max_age = cfg.auth.session_hours * 3600
    response.set_cookie(
        "planner_session",
        tokens.session,
        httponly=True,
        secure=cfg.auth.secure_cookie,
        samesite="lax",
        max_age=max_age,
    )
    response.set_cookie(
        "planner_csrf",
        tokens.csrf,
        secure=cfg.auth.secure_cookie,
        samesite="lax",
        max_age=max_age,
    )
    response.headers["Cache-Control"] = "no-store"
    return LoginResult(ok=True)


@router.get("/me")
async def me(response: Response) -> SessionInfo:
    response.headers["Cache-Control"] = "no-store"
    context = WorkspaceScope.current()
    return SessionInfo(
        enabled=cfg.auth.enabled,
        username=context.username if context else None,
        workspace_id=str(context.workspace_id) if context else None,
        example_slug=context.example_slug if context else None,
        simulation_at=context.simulation_at.isoformat()
        if context and context.simulation_at
        else None,
    )


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response) -> None:
    service: AuthService = request.app.state.auth
    await service.logout(request.cookies.get("planner_session", ""))
    response.delete_cookie("planner_session", secure=cfg.auth.secure_cookie, httponly=True)
    response.delete_cookie("planner_csrf", secure=cfg.auth.secure_cookie)
