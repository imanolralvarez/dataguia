"""Routes of the agent. It recommends; the decisions go through the usual routes."""

from fastapi import APIRouter
from pydantic import BaseModel

from dataguia.agent.models import AgentRun, Recommendation
from dataguia.api.deps import CompanyDep, ContainerDep, UserDep
from dataguia.settings import Locale

router = APIRouter(prefix="/companies/{company_id}/agent", tags=["agent"])


class PlanRequest(BaseModel):
    """Language of the explanations."""

    language: Locale


class QuestionRequest(BaseModel):
    """Question of the plan to study."""

    key: str


@router.get("/hint")
def hint(company_id: CompanyDep, key: str, container: ContainerDep) -> Recommendation:
    """Say what the file itself suggests about a question. Works without AI."""
    return container.agent.hint(company_id, key)


@router.post("/runs", status_code=201)
def plan(
    company_id: CompanyDep, request: PlanRequest, container: ContainerDep, user: UserDep
) -> AgentRun:
    """Plan what to check. Nothing is measured until the user starts it."""
    return container.agent.plan(company_id, user, request.language)


@router.post("/runs/{run_id}/question")
def ask(
    company_id: CompanyDep,
    run_id: str,
    request: QuestionRequest,
    container: ContainerDep,
    user: UserDep,
) -> Recommendation:
    """Study one question of the plan. Changes nothing."""
    return container.agent.ask(company_id, user, run_id, request.key)


@router.delete("/runs/{run_id}", status_code=204)
def stop(company_id: CompanyDep, run_id: str, container: ContainerDep, user: UserDep) -> None:
    """Stop and forget a run."""
    container.agent.stop(company_id, user, run_id)
