"""Routes to diagnose a table, decide about its findings and build the silver layer."""

from fastapi import APIRouter, Request, Response
from fastapi.concurrency import run_in_threadpool

from dataguia.api.deps import CompanyDep, ContainerDep, UserDep
from dataguia.api.files import read_limited
from dataguia.audit.export import export_sql
from dataguia.modeling.decisions import (
    DecisionRequest,
    Diagnosis,
    Impact,
    RuleInfo,
    SilverSummary,
    TableDecision,
)
from dataguia.regional import local_day
from dataguia.storage.backup import DeleteResult, RestoreError, RestoreResult
from dataguia.storage.warehouse import PublishResult, WarehouseStatus, schema_for

router = APIRouter(prefix="/companies/{company_id}", tags=["cleaning"])


@router.get("/tables/{table_id}/diagnosis")
def diagnose(company_id: CompanyDep, table_id: str, container: ContainerDep) -> Diagnosis:
    """Diagnose a table."""
    return container.cleaning.diagnose(company_id, table_id)


@router.post("/tables/{table_id}/findings/{finding_id}/preview")
def preview_fix(
    company_id: CompanyDep,
    table_id: str,
    finding_id: str,
    request: DecisionRequest,
    container: ContainerDep,
) -> Impact:
    """Show what a fix would change, without changing anything."""
    return container.cleaning.preview(company_id, table_id, finding_id, request)


@router.put("/tables/{table_id}/findings/{finding_id}/decision", status_code=204)
def decide(
    company_id: CompanyDep,
    table_id: str,
    finding_id: str,
    request: DecisionRequest,
    container: ContainerDep,
    user: UserDep,
) -> None:
    """Save what the user decided about a finding."""
    container.cleaning.decide(company_id, user, table_id, finding_id, request)


@router.put("/decisions", status_code=204)
def decide_many(
    company_id: CompanyDep, decisions: list[TableDecision], container: ContainerDep, user: UserDep
) -> None:
    """Save several decisions: all of them, or none."""
    container.cleaning.decide_many(company_id, user, decisions)


@router.delete("/tables/{table_id}/findings/{finding_id}/decision", status_code=204)
def undo_decision(
    company_id: CompanyDep, table_id: str, finding_id: str, container: ContainerDep, user: UserDep
) -> None:
    """Undo a decision."""
    container.cleaning.undo(company_id, user, table_id, finding_id)


@router.post("/tables/{table_id}/silver")
def build_silver(
    company_id: CompanyDep, table_id: str, container: ContainerDep, user: UserDep
) -> SilverSummary:
    """Apply the approved fixes to a copy and publish the silver table."""
    return container.cleaning.build_silver(company_id, user, table_id)


@router.get("/rules")
def list_rules(company_id: CompanyDep, container: ContainerDep) -> list[RuleInfo]:
    """List the remembered decisions."""
    return container.cleaning.list_rules(company_id)


@router.delete("/rules/{rule_id}", status_code=204)
def delete_rule(
    company_id: CompanyDep, rule_id: str, container: ContainerDep, user: UserDep
) -> None:
    """Forget a remembered decision."""
    container.cleaning.delete_rule(company_id, user, rule_id)


@router.get("/backup.zip")
def download_backup(company_id: CompanyDep, container: ContainerDep, user: UserDep) -> Response:
    """Everything of the company in one zip: originals, clean tables, model and log."""
    day = local_day(timezone=container.settings.validation.timezone).isoformat()
    return Response(
        container.backup.build(company_id, user),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="DataGuia-{company_id}-{day}.zip"'},
    )


@router.post("/restore", status_code=201)
async def restore_backup(
    request: Request, company_id: CompanyDep, container: ContainerDep, user: UserDep
) -> RestoreResult:
    """Bring a backup zip (the raw body) back into this company, which must be empty."""
    if container.settings.demo.enabled:
        # A zip from outside opens tables the demo never checked: not for strangers.
        raise RestoreError("restore_demo")
    content = await read_limited(request, container.settings.max_company_mb)
    return await run_in_threadpool(container.backup.restore, company_id, user, content)


@router.get("/warehouse")
def warehouse_status(company_id: CompanyDep, container: ContainerDep) -> WarehouseStatus:
    """Whether there is a business database to send the model to, and where."""
    target = container.warehouse.target
    return WarehouseStatus(
        configured=target is not None, target=target, schema_name=schema_for(company_id)
    )


@router.post("/warehouse")
def publish_to_warehouse(
    company_id: CompanyDep, container: ContainerDep, user: UserDep
) -> PublishResult:
    """Send the star model to the business database, replacing the previous copy."""
    return container.warehouse.publish(company_id, user)


@router.delete("", status_code=200)
def delete_company(
    company_id: CompanyDep, container: ContainerDep, user: UserDep, confirm: str = ""
) -> DeleteResult:
    """Delete every file and row of the company. ``confirm`` must repeat its name."""
    return container.backup.delete(company_id, user, confirm=confirm)


@router.get("/audit.sql")
def export_audit(company_id: CompanyDep, container: ContainerDep) -> Response:
    """Download the audit log as a SQL script."""
    return Response(
        export_sql(container.audit.list(company_id)),
        media_type="application/sql",
        headers={"Content-Disposition": f'attachment; filename="{company_id}.sql"'},
    )
