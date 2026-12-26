"""Diagnosis, user decisions, remembered rules and the silver layer."""

import datetime as dt
import hashlib
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from dataguia.audit.log import AuditLog
from dataguia.modeling.decisions import (
    ASKED_ONCE,
    Action,
    Card,
    ColumnSummary,
    DecisionInfo,
    DecisionRequest,
    Diagnosis,
    Impact,
    InvalidDecisionError,
    RuleInfo,
    SilverSummary,
    StepSummary,
    TableDecision,
    after_totals,
    mark_settled,
    removes_totals,
    safe_cards,
)
from dataguia.modeling.silver import SilverWork, copy_sql
from dataguia.regional import local_day
from dataguia.sql_guard import GuardError, SqlGuard
from dataguia.storage.metadata import Decision, NotFoundError, Rule, SilverBuild
from dataguia.storage.uploads import TableInfo, UploadService
from dataguia.storage.workspace import SILVER, Workspace
from dataguia.validation import (
    Finding,
    FixId,
    FixOption,
    TableReport,
    ValidationConfig,
    validate_table,
)
from dataguia.validation.models import FIX_STAGE

MAX_CACHED_REPORTS = 16
MAX_EXCEPTIONS_SHOWN = 5
# Edited SQL runs when the text is already tidy and before the types change.
EDITED_STAGE = FIX_STAGE[FixId.CLEAR]


@dataclass(frozen=True)
class _Step:
    finding: Finding
    sql: list[str]
    stage: int


def _choose_option(finding: Finding, request: DecisionRequest) -> FixOption | None:
    """Option the user picked, or ``None`` for ignored findings and edited SQL."""
    match request.action:
        case Action.IGNORE:
            return None
        case Action.ACCEPT:
            option = finding.default_option
        case Action.EDIT:
            if request.sql is not None:
                return None
            option = next((o for o in finding.options if o.id is request.option_id), None)
    if option is None:
        raise InvalidDecisionError("choose_an_option")
    return option


def _similarity(first: set[str], second: set[str]) -> float:
    return len(first & second) / len(first | second) if first | second else 0.0


class CleaningService:
    """Turns findings into decisions, and decisions into the silver layer."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        audit: AuditLog,
        uploads: UploadService,
        workspace: Callable[[str], Workspace],
        guard: SqlGuard,
        config: ValidationConfig,
        timeout_seconds: float,
        rule_similarity: float,
    ) -> None:
        self._sessions = sessions
        self._audit = audit
        self._uploads = uploads
        self._workspace = workspace
        self._guard = guard
        self._config = config
        self._timeout = timeout_seconds
        self._rule_similarity = rule_similarity
        # Bronze never changes, so its report is valid for the whole day.
        self._reports_lock = threading.Lock()
        self._reports: OrderedDict[tuple[str, str, dt.date], TableReport] = OrderedDict()

    # ------------------------------------------------------------ diagnosis

    def diagnose(self, company_id: str, table_id: str) -> Diagnosis:
        """Diagnose a bronze table and add the decisions already taken."""
        table = self._uploads.get_table(company_id, table_id)
        report = self.report(company_id, table)
        decisions = self._decisions(company_id, table, report)
        cards = [
            Card(finding=finding, decision=decisions.get(finding.id))
            for finding in report.findings
            if finding.id in decisions or not finding.only_by_rule
        ]
        if any(removes_totals(card) for card in cards):
            cards = [
                Card(finding=after_totals(card.finding), decision=card.decision) for card in cards
            ]
        cards = mark_settled(cards)
        return Diagnosis(
            table_id=table.id,
            table_name=table.name,
            row_count=report.row_count,
            kind=report.kind.kind,
            kind_evidence=report.kind.evidence,
            score=report.score,
            weights=self._config.weights,
            column_names=table.columns,
            columns=[
                ColumnSummary(
                    name=p.name,
                    original=p.original,
                    type=p.final_type,
                    expected_type=p.concept.type if p.concept else None,
                    confidence=p.vote.confidence,
                    null_ratio=p.null_ratio,
                    distinct=p.distinct,
                    minimum=p.minimum,
                    maximum=p.maximum,
                    top_values=[v.value for v in p.top_values],
                    exceptions=p.vote.exceptions[:MAX_EXCEPTIONS_SHOWN],
                )
                for p in report.columns
            ],
            cards=cards,
        )

    def report(self, company_id: str, table: TableInfo) -> TableReport:
        """Return the report of a bronze table, from memory if it was done today."""
        key = (company_id, table.id, self.today())
        with self._reports_lock:
            report = self._reports.get(key)
        if report is None:
            data = self._uploads.read_rows(company_id, table.id)
            report = validate_table(
                table.columns, data.columns, data.row_numbers, self._config, self.today()
            )
            with self._reports_lock:
                self._reports[key] = report
                while len(self._reports) > MAX_CACHED_REPORTS:
                    self._reports.popitem(last=False)
        return report

    def today(self) -> dt.date:
        """Day used by every rule about dates: the business's, not the server's."""
        return local_day(timezone=self._config.timezone)

    def local_day(self, moment: dt.datetime) -> dt.date:
        """The business's day for a saved moment."""
        return local_day(moment, self._config.timezone)

    def _finding(self, company_id: str, table: TableInfo, finding_id: str) -> Finding:
        for finding in self.report(company_id, table).findings:
            if finding.id == finding_id:
                return finding
        raise NotFoundError(finding_id)

    # ------------------------------------------------------------ decisions

    def decide(
        self,
        company_id: str,
        user: str,
        table_id: str,
        finding_id: str,
        request: DecisionRequest,
    ) -> None:
        """Save a decision. Nothing is applied until the silver layer is built."""
        self.decide_many(
            company_id,
            user,
            [TableDecision(table_id=table_id, finding_id=finding_id, request=request)],
        )

    def decide_many(self, company_id: str, user: str, decisions: list[TableDecision]) -> None:
        """Save several decisions: all of them, or none if one is not valid."""
        checked = [(item, *self._check(company_id, item)) for item in decisions]
        with self._sessions.begin() as session:
            for item, table, finding, option in checked:
                self._save_decision(session, company_id, user, item, table, finding, option)

    def _check(
        self, company_id: str, decision: TableDecision
    ) -> tuple[TableInfo, Finding, FixOption | None]:
        """Make sure the decision fits the finding, and find its correction."""
        table_id, finding_id, request = (
            decision.table_id,
            decision.finding_id,
            decision.request,
        )
        table = self._uploads.get_table(company_id, table_id)
        finding = self._finding(company_id, table, finding_id)
        sql = request.sql if request.action is Action.EDIT else None
        if sql is not None:
            self._guard.check_cleaning(sql, table=table.name, schema=SILVER)
            if request.remember:
                # It was written for this file; on another it could destroy data.
                raise InvalidDecisionError("edited_sql_not_remembered")
        option = _choose_option(finding, request)
        if request.remember and option and not option.reusable:
            raise InvalidDecisionError("fix_not_reusable")
        return table, finding, option

    def _save_decision(
        self,
        session: Session,
        company_id: str,
        user: str,
        decision: TableDecision,
        table: TableInfo,
        finding: Finding,
        option: FixOption | None,
    ) -> None:
        request = decision.request
        sql = request.sql if request.action is Action.EDIT else None
        # A rule holds for every month at once. If the table kept its own copy, changing the
        # answer later would leave that month different from the rest.
        for_all = finding.code in ASKED_ONCE and sql is None
        self._delete_decision(session, company_id, decision.table_id, decision.finding_id)
        if not for_all:
            session.add(
                Decision(
                    company_id=company_id,
                    table_id=decision.table_id,
                    finding_id=decision.finding_id,
                    action=request.action.value,
                    option_id=option.id.value if option else None,
                    sql=sql,
                    decided_by=user,
                )
            )
        self._audit.record(
            session,
            company_id,
            user,
            "finding_decided",
            table=table.name,
            finding=finding.code.value,
            columns=finding.columns,
            decision=request.action.value,
            option=option.id.value if option else None,
            proposed_sql=option.sql if option else ([sql] if sql else []),
        )
        if request.remember or for_all:
            self._save_rule(session, company_id, user, table, finding, request, option)

    def undo(self, company_id: str, user: str, table_id: str, finding_id: str) -> None:
        """Forget a decision. The next build of the silver layer won't apply it.

        A rule that gives the answer, or would give the same one again, goes with it: if it
        stayed, nothing would change.
        """
        table = self._uploads.get_table(company_id, table_id)
        finding = self._finding(company_id, table, finding_id)
        with self._sessions.begin() as session:
            own = session.scalar(
                select(Decision).where(
                    Decision.company_id == company_id,
                    Decision.table_id == table_id,
                    Decision.finding_id == finding_id,
                )
            )
            rules = session.scalars(select(Rule).where(Rule.company_id == company_id))
            repeating = [
                rule
                for rule in rules
                if self._covers(rule, table, finding) and (own is None or _same_answer(rule, own))
            ]
            self._delete_decision(session, company_id, table_id, finding_id)
            self._audit.record(
                session,
                company_id,
                user,
                "decision_undone",
                table=table.name,
                finding=finding.code.value,
                columns=finding.columns,
            )
            for rule in repeating:
                self._forget_rule(session, user, rule)

    @staticmethod
    def _delete_decision(session: Session, company_id: str, table_id: str, finding_id: str) -> None:
        session.execute(
            delete(Decision).where(
                Decision.company_id == company_id,
                Decision.table_id == table_id,
                Decision.finding_id == finding_id,
            )
        )

    def _decisions(
        self, company_id: str, table: TableInfo, report: TableReport
    ) -> dict[str, DecisionInfo]:
        """Decisions in force: the user's own, and then the remembered ones."""
        with self._sessions() as session:
            own = session.scalars(
                select(Decision).where(
                    Decision.company_id == company_id, Decision.table_id == table.id
                )
            )
            decisions = {d.finding_id: DecisionInfo.model_validate(d) for d in own}
            # If two cover the same table, the last answer wins.
            query = select(Rule).where(Rule.company_id == company_id).order_by(Rule.created_at)
            rules = list(session.scalars(query))
        for finding in report.findings:
            if finding.id in decisions:
                continue
            for rule in rules:
                if self._covers(rule, table, finding):
                    decisions[finding.id] = DecisionInfo(
                        action=Action.IGNORE if rule.action == Action.IGNORE else Action.EDIT,
                        option_id=FixId(rule.option_id) if rule.option_id else None,
                        sql=None,
                        from_rule=True,
                    )
        return decisions

    # ------------------------------------------------------------ rules

    def _covers(self, rule: Rule, table: TableInfo, finding: Finding) -> bool:
        """Whether a remembered decision answers this finding of this table."""
        if rule.finding_id != finding.id or not _still_valid(rule, finding):
            return False
        columns = {c.technical for c in table.columns}
        return _similarity(columns, set(rule.table_columns)) >= self._rule_similarity

    def list_rules(self, company_id: str) -> list[RuleInfo]:
        """Decisions the company asked to remember."""
        with self._sessions() as session:
            query = (
                select(Rule).where(Rule.company_id == company_id).order_by(Rule.created_at, Rule.id)
            )
            return [RuleInfo.model_validate(rule) for rule in session.scalars(query)]

    def delete_rule(self, company_id: str, user: str, rule_id: str) -> None:
        """Stop remembering a decision."""
        with self._sessions.begin() as session:
            rule = session.scalar(
                select(Rule).where(Rule.company_id == company_id, Rule.id == rule_id)
            )
            if rule is None:
                raise NotFoundError(rule_id)
            self._forget_rule(session, user, rule)

    def _forget_rule(self, session: Session, user: str, rule: Rule) -> None:
        self._audit.record(
            session,
            rule.company_id,
            user,
            "rule_deleted",
            finding=rule.code,
            columns=rule.finding_columns,
        )
        session.delete(rule)

    def _save_rule(
        self,
        session: Session,
        company_id: str,
        user: str,
        table: TableInfo,
        finding: Finding,
        request: DecisionRequest,
        option: FixOption | None,
    ) -> None:
        columns = sorted(c.technical for c in table.columns)
        previous = session.scalars(
            select(Rule).where(Rule.company_id == company_id, Rule.finding_id == finding.id)
        )
        for rule in previous:
            if rule.table_columns == columns:
                session.delete(rule)
        session.add(
            Rule(
                company_id=company_id,
                finding_id=finding.id,
                code=finding.code.value,
                finding_columns=finding.columns,
                table_columns=columns,
                action=request.action.value,
                option_id=option.id.value if option else None,
                loses=option.loses if option else [],
                created_by=user,
            )
        )
        self._audit.record(
            session,
            company_id,
            user,
            "rule_saved",
            finding=finding.code.value,
            columns=finding.columns,
            decision=request.action.value,
        )

    # ------------------------------------------------------------ silver layer

    def preview(
        self, company_id: str, table_id: str, finding_id: str, request: DecisionRequest
    ) -> Impact:
        """Try a fix on a throwaway copy and report what it would change."""
        table = self._uploads.get_table(company_id, table_id)
        finding = self._finding(company_id, table, finding_id)
        step = self._step(finding, request)
        if step is None:
            return Impact(changed_rows=0, deleted_rows=0, emptied_cells=0)
        # What the app recommends is approved along with it, so it counts too. For example,
        # "B/. 10.70" is only a text until it is read as a number.
        safe = safe_cards(self.diagnose(company_id, table_id))
        accepting = frozenset(card.finding.id for card in safe)
        earlier = [
            s
            for s in self._steps(company_id, table, accepting)
            if s.stage < step.stage and s.finding.id != finding_id
        ]
        with self._work(company_id, table) as work:
            for previous in earlier:
                work.apply(previous.sql)
            return work.apply_and_measure(step.sql)

    def measure(
        self, company_id: str, table: TableInfo, accepting: frozenset[str] = frozenset()
    ) -> Impact:
        """Try every approved fix on a throwaway copy and report what they would change.

        ``accepting`` adds findings whose recommended fix is about to be approved.
        """
        with self._work(company_id, table) as work:
            for step in self._steps(company_id, table, accepting):
                work.apply(step.sql)
            return work.measure_total()

    def build_silver(self, company_id: str, user: str, table_id: str) -> SilverSummary:
        """Apply every approved fix to a copy and publish it as the silver table."""
        table = self._uploads.get_table(company_id, table_id)
        before = self.report(company_id, table)
        steps = self._steps(company_id, table)
        done: list[StepSummary] = []
        try:
            with self._work(company_id, table) as work:
                for step in steps:
                    impact = work.apply_and_measure(step.sql)
                    final_sql = [
                        self._guard.check_cleaning(sql, table=table.name, schema=SILVER)
                        for sql in step.sql
                    ]
                    done.append(
                        StepSummary(
                            finding_id=step.finding.id,
                            code=step.finding.code,
                            columns=step.finding.columns,
                            sql=final_sql,
                            **impact.model_dump(),
                        )
                    )
                total = work.measure_total()
                row_numbers, data = work.read_as_text()
                work.publish()
        except GuardError as exc:
            failed = steps[len(done)].finding if len(done) < len(steps) else None
            with self._sessions.begin() as session:
                self._audit.record(
                    session,
                    company_id,
                    user,
                    "silver_failed",
                    table=table.name,
                    finding=failed.code.value if failed else None,
                    error=exc.code.value,
                )
            raise
        after = validate_table(table.columns, data, row_numbers, self._config, self.today())
        self._record_build(company_id, user, table, done)
        return SilverSummary(
            table_name=table.name,
            rows_before=before.row_count,
            rows_after=after.row_count,
            changed_rows=total.changed_rows,
            deleted_rows=total.deleted_rows,
            emptied_cells=total.emptied_cells,
            score_before=before.score,
            score_after=after.score,
            steps=done,
        )

    @contextmanager
    def _work(self, company_id: str, table: TableInfo) -> Iterator[SilverWork]:
        columns = [c.technical for c in table.columns]
        with self._workspace(company_id).connect() as con:
            work = SilverWork(con, self._guard, table.name, columns, self._timeout)
            try:
                yield work
            finally:
                work.discard()

    def _step(self, finding: Finding, request: DecisionRequest | DecisionInfo) -> _Step | None:
        if request.action is Action.IGNORE:
            return None
        if request.action is Action.EDIT and request.sql is not None:
            return _Step(finding, [request.sql], EDITED_STAGE)
        choice = DecisionRequest(action=request.action, option_id=request.option_id)
        option = _choose_option(finding, choice)
        return _Step(finding, option.sql, FIX_STAGE[option.id]) if option else None

    def _steps(
        self, company_id: str, table: TableInfo, accepting: frozenset[str] = frozenset()
    ) -> list[_Step]:
        report = self.report(company_id, table)
        decisions = self._decisions(company_id, table, report)
        for finding in report.findings:
            if finding.id in accepting and finding.default_option:
                decisions.setdefault(
                    finding.id,
                    DecisionInfo(
                        action=Action.ACCEPT, option_id=finding.default_option.id, sql=None
                    ),
                )
        steps = [
            step
            for finding in report.findings
            if (decision := decisions.get(finding.id)) and (step := self._step(finding, decision))
        ]
        return sorted(steps, key=lambda step: step.stage)

    def signature(self, company_id: str, table: TableInfo) -> str:
        """Fingerprint of the decisions in force, to know if silver is up to date."""
        steps = self._steps(company_id, table)
        text = "\n".join(sql for step in steps for sql in step.sql)
        return hashlib.sha256(text.encode()).hexdigest()

    def built_signatures(self, company_id: str) -> dict[str, str]:
        """Table -> fingerprint of the decisions its clean version was made with."""
        with self._sessions() as session:
            query = select(SilverBuild).where(SilverBuild.company_id == company_id)
            return {build.table_id: build.signature for build in session.scalars(query)}

    def _record_build(
        self, company_id: str, user: str, table: TableInfo, done: list[StepSummary]
    ) -> None:
        with self._sessions.begin() as session:
            session.execute(delete(SilverBuild).where(SilverBuild.table_id == table.id))
            session.add(
                SilverBuild(
                    table_id=table.id,
                    company_id=company_id,
                    signature=self.signature(company_id, table),
                )
            )
            start = copy_sql(table.name, table.name)
            self._audit.record(session, company_id, user, "silver_started", start, table=table.name)
            for step in done:
                self._audit.record(
                    session,
                    company_id,
                    user,
                    "silver_step",
                    ";\n".join(step.sql),
                    table=table.name,
                    finding=step.code.value,
                    columns=step.columns,
                    changed_rows=step.changed_rows,
                    deleted_rows=step.deleted_rows,
                    emptied_cells=step.emptied_cells,
                )
            self._audit.record(
                session, company_id, user, "silver_built", table=table.name, steps=len(done)
            )


def _same_answer(rule: Rule, decision: Decision) -> bool:
    """Leaving it as it is, or the same fix. SQL of one's own is never in a rule."""
    ignored = [answer.action == Action.IGNORE for answer in (rule, decision)]
    return ignored[0] is ignored[1] and rule.option_id == decision.option_id


def _still_valid(rule: Rule, finding: Finding) -> bool:
    """A rule must not lose values the user never saw when they approved it."""
    if rule.action == Action.IGNORE:
        return True
    option = next((o for o in finding.options if o.id == rule.option_id), None)
    return option is not None and option.reusable and set(option.loses) <= set(rule.loses)
