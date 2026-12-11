from fastapi import APIRouter, HTTPException, Request
from starlette.responses import Response

from src.api.sandbox.dto import ExampleSummary
from src.api.sandbox.schemas import ExampleInfo, SandboxStarted, StartSandbox
from src.api.sandbox.service import ExampleMissingError, SandboxService

router = APIRouter(prefix="/api/sandbox", tags=["sandbox"])


@router.get("/examples", response_model=list[ExampleInfo])
async def examples(request: Request) -> list[ExampleSummary]:
    service: SandboxService = request.app.state.sandbox
    return await service.list_examples()


@router.post("/start")
async def start(body: StartSandbox, request: Request) -> SandboxStarted:
    service: SandboxService = request.app.state.sandbox
    try:
        workspace_id = await service.start(body.example_slug, body.planning_date)
    except ExampleMissingError as exc:
        raise HTTPException(404, "Пример ещё не подготовлен") from exc
    return SandboxStarted(workspace_id=workspace_id)


@router.get("/examples/{slug}/files")
async def files(slug: str, request: Request) -> Response:
    service: SandboxService = request.app.state.sandbox
    try:
        data = await service.source_files(slug)
    except ExampleMissingError as exc:
        raise HTTPException(404, "Пример ещё не подготовлен") from exc
    return Response(
        data,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="example-files.zip"',
            "Cache-Control": "private, no-store",
        },
    )
