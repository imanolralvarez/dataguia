"""Routes of the AI layer. Everything else works without them."""

from fastapi import APIRouter
from pydantic import BaseModel

from dataguia.advisor.explain import Explanation
from dataguia.api.deps import CompanyDep, ContainerDep, UserDep
from dataguia.llm import LLMErrorCode
from dataguia.settings import Locale

router = APIRouter(tags=["ai"])


class AIStatus(BaseModel):
    """Whether the AI can be used, and if not, why."""

    enabled: bool
    ready: bool
    provider: str | None = None
    """Code of the provider. Its name is ``ai_providers.<code>``."""
    model: str | None
    problem: LLMErrorCode | None
    local: bool = True
    """Whether the data stays on this computer."""
    agent: bool = False
    """Whether the agent can be used now."""


class ExplainRequest(BaseModel):
    """Language of the answer and privacy choice."""

    language: Locale
    mask_sensitive: bool = True


@router.get("/ai")
def ai_status(container: ContainerDep) -> AIStatus:
    """Tell whether the AI is configured and answering."""
    provider = container.llm
    if provider is None:
        return AIStatus(enabled=False, ready=False, model=None, problem=LLMErrorCode.DISABLED)
    problem = provider.check()
    return AIStatus(
        enabled=True,
        ready=problem is None,
        provider=provider.name,
        model=provider.model,
        problem=problem,
        local=provider.is_local,
        agent=problem is None and container.agent.is_enabled,
    )


@router.post("/companies/{company_id}/tables/{table_id}/explanation")
def explain_table(
    company_id: CompanyDep,
    table_id: str,
    request: ExplainRequest,
    container: ContainerDep,
    user: UserDep,
) -> Explanation:
    """Explain a table with AI. Only the schema and up to 20 rows are sent."""
    return container.explainer.explain(
        company_id,
        user,
        table_id,
        locale=request.language,
        mask_sensitive=request.mask_sensitive,
    )
