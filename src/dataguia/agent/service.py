"""The agent: plan, act and check. It recommends; it never decides.

The model chooses steps from a closed list and, at the end, an answer. The code runs the
steps, checks the answer and writes everything in the audit log.
"""

import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy.orm import Session, sessionmaker

from dataguia.advisor.models import Relation
from dataguia.agent import prompts
from dataguia.agent.checks import check_connection, check_finding, suggest
from dataguia.agent.models import (
    ASK_USER,
    CONNECTION,
    LEAVE,
    NO,
    YES,
    AgentConfig,
    AgentLimitError,
    AgentRun,
    Evidence,
    PlanItem,
    Recommendation,
    Tool,
    finding_key,
    relation_key,
)
from dataguia.agent.prompts import Answer, Plan, QuestionFacts
from dataguia.audit.log import AuditLog
from dataguia.i18n import get_translator
from dataguia.llm import (
    LLMConfig,
    LLMError,
    LLMErrorCode,
    LLMProvider,
    ask_structured,
    safe_name,
)
from dataguia.llm.metering import CallLedger
from dataguia.modeling.cleaning import CleaningService
from dataguia.modeling.decisions import Action, DecisionRequest, Diagnosis, safe_cards
from dataguia.modeling.gold import GoldService
from dataguia.modeling.review import ReviewService
from dataguia.settings import Locale
from dataguia.storage.metadata import NotFoundError
from dataguia.storage.uploads import UploadService
from dataguia.validation import Finding, FindingCode, ValidationConfig
from dataguia.validation.context import TableContext
from dataguia.validation.rules_values import usual_for_product

_NUMBERS = frozenset(
    {
        FindingCode.COHERENCE_TOTAL,
        FindingCode.NUMBER_OUTLIER,
        FindingCode.NUMBER_NEGATIVE,
        FindingCode.NUMBER_ZERO,
    }
)


@dataclass(frozen=True)
class _Question:
    """A pending question and everything needed to study it."""

    key: str
    facts: QuestionFacts
    table: str
    columns: list[str]
    table_id: str | None = None
    finding: Finding | None = None
    relation: Relation | None = None
    names: dict[str, str] = field(default_factory=dict)
    """Real column -> name for the model."""


@dataclass
class _Run:
    company_id: str
    locale: Locale
    steps: dict[str, list[Tool]]
    deadline: float | None = None
    """Set by the first question: reading the plan takes no time from the run."""
    done: set[str] = field(default_factory=set)


class AgentService:
    """Studies the pending questions of a company."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        audit: AuditLog,
        uploads: UploadService,
        cleaning: CleaningService,
        gold: GoldService,
        review: ReviewService,
        provider: LLMProvider | None,
        ledger: CallLedger,
        config: AgentConfig,
        llm_config: LLMConfig,
        validation: ValidationConfig,
        sure_match: float,
    ) -> None:
        self._sessions = sessions
        self._audit = audit
        self._uploads = uploads
        self._cleaning = cleaning
        self._gold = gold
        self._review = review
        self._provider = provider
        self._ledger = ledger
        self._config = config
        self._llm_config = llm_config
        self._validation = validation
        self._sure_match = sure_match
        self._lock = threading.Lock()
        self._runs: OrderedDict[str, _Run] = OrderedDict()

    @property
    def is_enabled(self) -> bool:
        """Whether the agent can be used."""
        return self._config.enabled and self._provider is not None

    # ------------------------------------------------------------ plan

    def plan(self, company_id: str, user: str, locale: Locale) -> AgentRun:
        """Let the model choose what to check. Nothing is measured yet."""
        provider = self._ready(company_id, user)
        questions = self._questions(company_id)
        chosen, left_out = self._within_limit(questions)
        run = AgentRun(id=uuid.uuid4().hex, items=[], left_out=left_out)
        if not chosen:
            return run
        facts = [question.facts for question in chosen]
        try:
            answer = ask_structured(
                provider,
                prompts.plan_messages(facts, locale),
                Plan,
                self._llm_config.max_attempts,
                prompts.plan_check(facts, locale),
                prompts.plan_schema(facts),
            )
        except LLMError as exc:
            self._failed(company_id, user, exc, "plan")
            raise
        planned = {item.question: item for item in answer.value.items}
        for question in chosen:
            item = planned[question.facts.id]
            run.items.append(
                PlanItem(
                    key=question.key,
                    problem=question.facts.problem,
                    table=question.table,
                    columns=question.columns,
                    steps=list(dict.fromkeys(item.steps)),
                    why=item.why,
                )
            )
        self._remember(run, company_id, locale)
        self._record(
            company_id,
            user,
            "agent_planned",
            run=run.id,
            provider=provider.name,
            model=provider.model,
            language=locale.value,
            attempts=answer.attempts,
            rows_sent=0,
            columns_sent=sorted({c for question in chosen for c in question.columns}),
            steps={item.key: [step.value for step in item.steps] for item in run.items},
        )
        return run

    def _within_limit(self, questions: list[_Question]) -> tuple[list[_Question], int]:
        """As many questions as fit, counting every step they could need."""
        chosen: list[_Question] = []
        steps = 0
        for question in questions:
            steps += len(question.facts.allowed_steps)
            if steps > self._config.max_steps:
                break
            chosen.append(question)
        return chosen, len(questions) - len(chosen)

    # ------------------------------------------------------------ without AI

    def hint(self, company_id: str, key: str) -> Recommendation:
        """What the file itself says about a question. No model, nothing is changed."""
        question = self._question(company_id, key)
        choice, evidence = ASK_USER, list[Evidence]()
        if question.finding is not None and question.finding.code in _NUMBERS:
            evidence = self._compare_product(company_id, question)
            choice = suggest(question.finding.code, evidence)
        return Recommendation(key=key, choice=choice, reason=None, evidence=evidence, note=None)

    def wording(self, company_id: str, key: str, locale: Locale) -> tuple[str, dict[str, str]]:
        """A question and what its buttons say, as the app writes them: without the values."""
        question = self._question(company_id, key)
        texts = get_translator().catalogs[locale]
        if question.finding is None:
            return texts["review.relation_question"], {
                YES: texts["review.relation_yes"],
                NO: texts["review.relation_no"],
            }
        asks = f"asks.{question.finding.code.value}"
        fixes = [option.id.value for option in question.finding.options]
        answers = {fix: texts[f"{asks}.{fix}"] for fix in fixes}
        return texts[f"{asks}.question"], {**answers, LEAVE: texts[f"{asks}.keep"]}

    def _question(self, company_id: str, key: str) -> _Question:
        question = next((q for q in self._questions(company_id) if q.key == key), None)
        if question is None:
            raise NotFoundError(key)
        return question

    # ------------------------------------------------------------ act and check

    def ask(self, company_id: str, user: str, run_id: str, key: str) -> Recommendation:
        """Run the steps of a question and recommend an answer."""
        provider = self._ready(company_id, user)
        run = self._start_question(company_id, run_id, key)
        question = self._question(company_id, key)
        evidence: list[Evidence] = []
        for step in run.steps[key]:
            found = self._measure(company_id, question, step)
            evidence += found
            self._record(
                company_id,
                user,
                "agent_step",
                run=run_id,
                question=key,
                step=step.value,
                measured=[item.model_dump() for item in found],
            )
        choice = ASK_USER
        reason: str | None = None
        note: str | None = "model_failed"
        # The model sees the same numbers, with names that can't carry instructions.
        hidden = [self._hide_names(question, item) for item in evidence]
        facts = question.facts
        try:
            answer = ask_structured(
                provider,
                prompts.answer_messages(facts, hidden, run.locale),
                Answer,
                self._llm_config.max_attempts,
                prompts.answer_check(facts, hidden, run.locale),
                prompts.answer_schema(facts),
            ).value
        except LLMError as exc:
            if exc.code is not LLMErrorCode.INVALID_ANSWER:
                self._failed(company_id, user, exc, key)
                raise
        else:
            problem = self._check(question, answer.choice, evidence)
            choice, reason, note = answer.choice, answer.reason, None
            if problem:
                choice, reason, note = ASK_USER, None, problem
        recommendation = Recommendation(
            key=key, choice=choice, reason=reason, evidence=evidence, note=note
        )
        self._record(
            company_id,
            user,
            "agent_recommended",
            run=run_id,
            question=key,
            model=provider.model,
            choice=choice,
            note=note,
        )
        return recommendation

    def stop(self, company_id: str, user: str, run_id: str) -> None:
        """Forget a run. The questions stay as they were."""
        with self._lock:
            self._get_run(company_id, run_id)
            del self._runs[run_id]
        self._record(company_id, user, "agent_stopped", run=run_id)

    def _check(self, question: _Question, choice: str, evidence: list[Evidence]) -> str | None:
        if question.finding is None:
            return check_connection(choice, evidence, self._sure_match)
        return check_finding(choice, question.finding.code, evidence)

    # ------------------------------------------------------------ questions

    def _questions(self, company_id: str) -> list[_Question]:
        """The same questions of the review screen, in the same order."""
        review = self._review.review(company_id)
        number = iter(range(1, 10_000))
        found: list[_Question] = []
        for item in review.relations:
            if item.accepted is None:
                found.append(self._about_relation(f"q{next(number)}", item.relation))
        for table in review.tables:
            safe = {card.finding.id for card in safe_cards(table)}
            for card in table.cards:
                finding = card.finding
                if (
                    card.decision is None
                    and not card.settled
                    and finding.options
                    and finding.id not in safe
                ):
                    found.append(
                        self._about_finding(company_id, f"q{next(number)}", table, finding)
                    )
        return found

    @staticmethod
    def _about_relation(number: str, relation: Relation) -> _Question:
        columns = [relation.left_column, relation.right_column]
        facts = QuestionFacts(
            id=number,
            problem=CONNECTION,
            table_kind=None,
            columns=[safe_name(name, f"column_{i}") for i, name in enumerate(columns, 1)],
            affected_rows=0,
            total_rows=0,
            choices=[YES, NO, ASK_USER],
            allowed_steps=[Tool.CHECK_CONNECTION],
        )
        tables = f"{relation.left_table}, {relation.right_table}"
        return _Question(relation_key(relation), facts, tables, columns, relation=relation)

    def _about_finding(
        self, company_id: str, number: str, table: Diagnosis, finding: Finding
    ) -> _Question:
        names = {
            column.technical: safe_name(column.technical, f"column_{i}")
            for i, column in enumerate(table.column_names, 1)
        }
        steps = [Tool.MEASURE_OPTION]
        if finding.code in _NUMBERS:
            steps.append(Tool.COMPARE_PRODUCT)
        facts = QuestionFacts(
            id=number,
            problem=finding.code.value,
            table_kind=table.kind,
            columns=[names[column] for column in finding.columns],
            affected_rows=finding.affected_rows,
            total_rows=table.row_count,
            choices=[*(option.id.value for option in finding.options), LEAVE, ASK_USER],
            allowed_steps=steps,
        )
        if finding.code is FindingCode.NEGATIVE_STOCK and self._gold.status(company_id).build:
            facts.allowed_steps.append(Tool.CHECK_QUALITY)
        return _Question(
            finding_key(table.table_id, finding.id),
            facts,
            table.table_name,
            list(finding.columns),
            table_id=table.table_id,
            finding=finding,
            names=names,
        )

    # ------------------------------------------------------------ steps

    def _measure(self, company_id: str, question: _Question, step: Tool) -> list[Evidence]:
        steps: dict[Tool, Callable[[str, _Question], list[Evidence]]] = {
            Tool.MEASURE_OPTION: self._measure_options,
            Tool.COMPARE_PRODUCT: self._compare_product,
            Tool.CHECK_CONNECTION: self._measure_connection,
            Tool.CHECK_QUALITY: self._read_quality,
        }
        return steps[step](company_id, question)

    def _measure_options(self, company_id: str, question: _Question) -> list[Evidence]:
        """Try each correction on a copy that is thrown away."""
        finding = question.finding
        if finding is None or question.table_id is None:
            return []
        found = []
        for option in finding.options:
            request = DecisionRequest(action=Action.EDIT, option_id=option.id)
            impact = self._cleaning.preview(company_id, question.table_id, finding.id, request)
            params: dict[str, str | int | float] = {
                "option": option.id.value,
                "changed": impact.changed_rows,
                "deleted": impact.deleted_rows,
                "emptied": impact.emptied_cells,
            }
            found.append(Evidence(code="measured", params=params))
        return found

    def _compare_product(self, company_id: str, question: _Question) -> list[Evidence]:
        """How many of the affected rows have the usual value of their product."""
        finding = question.finding
        if finding is None or question.table_id is None:
            return []
        info = self._uploads.get_table(company_id, question.table_id)
        data = self._uploads.read_rows(company_id, info.id)
        report = self._cleaning.report(company_id, info)
        today = self._cleaning.today()
        ctx = TableContext(report.columns, data.columns, data.row_numbers, self._validation, today)
        found = []
        for profile in ctx.numeric_profiles():
            if profile.name not in finding.columns:
                continue
            numbers = ctx.numbers(profile)
            affected = [number for number in numbers if number[0] in finding.rows]
            usual = usual_for_product(ctx, affected, numbers)
            params: dict[str, str | int | float] = {
                "column": profile.name,
                "rows": len(affected),
                "usual": len(usual),
            }
            found.append(Evidence(code="usual", params=params))
        if finding.code is FindingCode.NUMBER_NEGATIVE and ctx.total_columns:
            quantity, _, total = ctx.total_columns
            negative = [
                {row for row, _, value in ctx.numbers(profile) if value < 0}
                for profile in (quantity, total)
            ]
            both = finding.rows & negative[0] & negative[1]
            params = {"rows": len(finding.rows), "both": len(both)}
            found.append(Evidence(code="return", params=params))
        return found

    @staticmethod
    def _measure_connection(_: str, question: _Question) -> list[Evidence]:
        relation = question.relation
        if relation is None:
            return []
        # Rounded down, so it never looks better than it is.
        params: dict[str, str | int | float] = {
            "percent": int(relation.match_ratio * 100),
            "zeros": int(relation.zeros_differ),
        }
        return [Evidence(code="connection", params=params)]

    def _read_quality(self, company_id: str, _: _Question) -> list[Evidence]:
        build = self._gold.status(company_id).build
        if build is None:
            return []
        passed = sum(result.passed for result in build.tests)
        return [Evidence(code="quality", params={"passed": passed, "total": len(build.tests)})]

    @staticmethod
    def _hide_names(question: _Question, evidence: Evidence) -> Evidence:
        column = evidence.params.get("column")
        if column is None:
            return evidence
        name = question.names.get(str(column), "column")
        return Evidence(code=evidence.code, params={**evidence.params, "column": name})

    # ------------------------------------------------------------ runs

    def _ready(self, company_id: str, user: str) -> LLMProvider:
        if self._provider is None or not self._config.enabled:
            raise LLMError(LLMErrorCode.DISABLED)
        return self._ledger.meter(self._provider, company_id, user)

    def _remember(self, run: AgentRun, company_id: str, locale: Locale) -> None:
        state = _Run(
            company_id=company_id,
            locale=locale,
            steps={item.key: list(item.steps) for item in run.items},
        )
        with self._lock:
            self._runs[run.id] = state
            while len(self._runs) > self._config.max_runs:
                self._runs.popitem(last=False)

    def _get_run(self, company_id: str, run_id: str) -> _Run:
        run = self._runs.get(run_id)
        if run is None or run.company_id != company_id:
            raise NotFoundError(run_id)
        return run

    def _start_question(self, company_id: str, run_id: str, key: str) -> _Run:
        with self._lock:
            run = self._get_run(company_id, run_id)
            if key not in run.steps:
                raise NotFoundError(key)
            now = time.monotonic()
            if run.deadline is None:
                run.deadline = now + self._config.max_seconds
            if key in run.done or now > run.deadline:
                raise AgentLimitError
            run.done.add(key)
            return run

    def _failed(self, company_id: str, user: str, error: LLMError, where: str) -> None:
        self._record(company_id, user, "agent_failed", error=error.code.value, where=where)

    def _record(self, company_id: str, user: str, action: str, **detail: object) -> None:
        with self._sessions.begin() as session:
            self._audit.record(session, company_id, user, action, None, **detail)
