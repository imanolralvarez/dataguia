"""Routes to upload files and look at the bronze tables."""

from functools import partial
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Header, Query, Request
from fastapi.concurrency import run_in_threadpool

from dataguia.api.deps import CompanyDep, ContainerDep, UserDep
from dataguia.api.schemas import TablePreview
from dataguia.audit.log import AuditRecord
from dataguia.ingestion import IngestionError, IngestionErrorCode
from dataguia.storage.uploads import BYTES_PER_MB, TableInfo, UploadResult

router = APIRouter(prefix="/companies/{company_id}", tags=["files"])


async def read_limited(request: Request, limit_mb: int) -> bytes:
    """Read the body in chunks and stop as soon as it goes over the limit."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit_mb * BYTES_PER_MB:
            raise IngestionError(IngestionErrorCode.TOO_LARGE, limit_mb=limit_mb)
    return bytes(body)


@router.post("/files", status_code=201)
async def upload_file(
    request: Request,
    company_id: CompanyDep,
    container: ContainerDep,
    user: UserDep,
    x_filename: Annotated[str, Header(min_length=1, max_length=2000)],
    without_people: bool = False,
) -> UploadResult:
    """Upload a file as the raw request body. ``X-Filename`` is percent-encoded.

    With ``without_people`` the columns about people are left out before storing anything.
    """
    demo = container.settings.demo
    if demo.enabled:
        # A script could open endless demo spaces: all of them share one limit.
        await run_in_threadpool(container.demo_sweeper.make_room, demo.max_total_mb)
    content = await read_limited(request, container.settings.max_upload_mb)
    return await run_in_threadpool(
        partial(container.uploads.load, without_people=without_people),
        company_id,
        user,
        unquote(x_filename),
        content,
    )


@router.get("/tables")
def list_tables(company_id: CompanyDep, container: ContainerDep) -> list[TableInfo]:
    """List the bronze tables of the company."""
    return container.uploads.list_tables(company_id)


@router.get("/tables/{table_id}/preview")
def preview_table(
    company_id: CompanyDep,
    table_id: str,
    container: ContainerDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
) -> TablePreview:
    """Show the first rows of a bronze table."""
    data = container.uploads.read_rows(company_id, table_id, limit)
    rows = [list(row) for row in zip(*data.columns.values(), strict=True)]
    return TablePreview(columns=list(data.columns), rows=rows)


@router.get("/audit")
def list_audit(company_id: CompanyDep, container: ContainerDep) -> list[AuditRecord]:
    """Show everything that happened in the company's workspace."""
    return container.audit.list(company_id)
