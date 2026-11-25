"""Routes of the agent. It recommends; the decisions go through the usual routes."""

from fastapi import APIRouter
from pydantic import BaseModel

from dataguia.agent.models import AgentRun, Recommendation
from dataguia.api.deps import LOCAL_USER, CompanyDep, ContainerDep
from dataguia.settings import Locale

router = APIRouter(prefix="/companies/{company_id}/agent/runs", tags=["agent"])


class PlanRequest(BaseModel):
    """Language of the explanations."""

    language: Locale


class QuestionRequest(BaseModel):
    """Question of the plan to study."""

    key: str


@router.post("", status_code=201)
def plan(company_id: CompanyDep, request: PlanRequest, container: ContainerDep) -> AgentRun:
    """Plan what to check. Nothing is measured until the user starts it."""
    return container.agent.plan(company_id, LOCAL_USER, request.language)


@router.post("/{run_id}/question")
def ask(
    company_id: CompanyDep, run_id: str, request: QuestionRequest, container: ContainerDep
) -> Recommendation:
    """Study one question of the plan. Changes nothing."""
    return container.agent.ask(company_id, LOCAL_USER, run_id, request.key)


@router.delete("/{run_id}", status_code=204)
def stop(company_id: CompanyDep, run_id: str, container: ContainerDep) -> None:
    """Stop and forget a run."""
    container.agent.stop(company_id, LOCAL_USER, run_id)
