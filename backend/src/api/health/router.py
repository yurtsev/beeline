from fastapi import APIRouter, Response

from src.core.health.service import database_ready

router = APIRouter(tags=["health"])


@router.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
async def ready(response: Response) -> dict[str, str]:
    if not await database_ready():
        response.status_code = 503
        return {"status": "degraded"}
    return {"status": "ok"}
