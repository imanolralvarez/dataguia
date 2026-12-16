"""Routes of the AI. It understands and recommends; decisions go through the usual routes."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from dataguia.agent.chat_models import ChatAnswer, ChatRequest, ReadAnswer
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


class ChatQuestion(BaseModel):
    """A question in the person's words, and the one before to follow the conversation."""

    question: str = Field(min_length=2, max_length=300)
    previous: ChatRequest | None = None


class ReplyRequest(BaseModel):
    """What the person wrote about a question of the review screen."""

    key: str
    text: str = Field(min_length=1, max_length=300)
    language: Locale


@router.post("/chat")
def chat(
    company_id: CompanyDep, request: ChatQuestion, container: ContainerDep, user: UserDep
) -> ChatAnswer:
    """Answer a question about the numbers. The AI understands it; the code answers."""
    return container.chat.ask(company_id, user, request.question, request.previous)


@router.post("/chat/request")
def chat_request(
    company_id: CompanyDep, request: ChatRequest, container: ContainerDep, user: UserDep
) -> ChatAnswer:
    """Answer a suggestion of the chat. Works without AI."""
    return container.chat.answer(company_id, user, request)


@router.post("/reply")
def reply(
    company_id: CompanyDep, request: ReplyRequest, container: ContainerDep, user: UserDep
) -> ReadAnswer:
    """Say which answer of a pending question the person means. Changes nothing."""
    asked, answers = container.agent.wording(company_id, request.key, request.language)
    return container.chat.read_reply(company_id, user, asked, answers, request.text)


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
