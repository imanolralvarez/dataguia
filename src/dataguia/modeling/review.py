"""Reviews every table at once, and applies what the user approved in one go."""

import datetime as dt
import hashlib
import threading
from collections import defaultdict

from dataguia.modeling.cleaning import CleaningService
from dataguia.modeling.decisions import (
    Action,
    DecisionRequest,
    TableDecision,
    ask_once,
    safe_cards,
)
from dataguia.modeling.gold import MONTHLY_KINDS, GoldService
from dataguia.modeling.gold_models import (
    GoldBuildInfo,
    RelationRequest,
    RelationStatus,
    is_sure,
)
from dataguia.modeling.review_models import (
    ApplyResult,
    NothingToUndoError,
    Review,
    ReviewChangedError,
    TableChange,
)
from dataguia.modeling.snapshots import SnapshotService
from dataguia.storage.uploads import TableInfo, UploadService


def _known_date(current: GoldBuildInfo | None, table: str | None) -> dt.date | None:
    """Day of the published stock, only if it comes from this same table."""
    if current is None or table is None:
        return None
    sources = {
        source.table
        for entry in current.dictionary
        if entry.table == "fact_stock"
        for source in entry.sources
    }
    return current.stock_date if table in sources else None


class ReviewService:
    """Joins the diagnosis of the tables with the questions of the model."""

    def __init__(
        self,
        uploads: UploadService,
        cleaning: CleaningService,
        gold: GoldService,
        snapshots: SnapshotService,
    ) -> None:
        self._uploads = uploads
        self._cleaning = cleaning
        self._gold = gold
        self._snapshots = snapshots
        # One apply or undo at a time per company.
        self._locks: defaultdict[str, threading.Lock] = defaultdict(threading.Lock)

    def review(self, company_id: str) -> Review:
        """Gather everything the user has to decide. Only reads."""
        tables = self._tables(company_id)
        questions = self._gold.questions(company_id)
        model = self._gold.status(company_id)
        used = {info.id for info in questions.tables}
        kinds = {self._kind(company_id, info) for info in questions.tables}
        is_current = model.current is not None and not model.outdated
        not_joined = {p.table for p in model.problems if p.code == "month_not_joined"}
        return Review(
            tables=ask_once([self._cleaning.diagnose(company_id, info.id) for info in tables]),
            relations=questions.relations,
            stock_table=questions.stock_table,
            stock_date=_known_date(model.current, questions.stock_table),
            unused_tables=[
                info.name
                for info in tables
                if info.id not in used
                and (kind := self._kind(company_id, info)) in kinds
                # Months of sales or expenses join, unless their columns changed.
                and (kind not in MONTHLY_KINDS or info.name in not_joined)
            ],
            token=self._token(company_id, tables, questions.relations),
            applied=is_current and bool(tables) and not self._stale(company_id, tables),
        )

    def changes(self, company_id: str, accept_safe: bool = False) -> list[TableChange]:
        """Measure what applying would change, on copies that are thrown away."""
        changes: list[TableChange] = []
        for info in self._tables(company_id):
            safe = safe_cards(self._cleaning.diagnose(company_id, info.id)) if accept_safe else []
            impact = self._cleaning.measure(
                company_id, info, frozenset(card.finding.id for card in safe)
            )
            changes.append(
                TableChange(table_name=info.name, rows_before=info.row_count, **impact.model_dump())
            )
        return changes

    def apply(
        self,
        company_id: str,
        user: str,
        stock_date: dt.date | None,
        token: str,
        accept_safe: bool = False,
    ) -> ApplyResult:
        """Create the clean tables that changed, and then the model. All or nothing.

        The token proves that the user approved exactly what would be applied now.
        ``accept_safe`` also approves what the review listed as safe: see ``_accept_safe``.
        """
        with self._locks[company_id]:
            self._snapshots.recover(company_id, user)
            tables = self._tables(company_id)
            relations = self._gold.questions(company_id).relations
            if token != self._token(company_id, tables, relations):
                raise ReviewChangedError
            if accept_safe:
                self._accept_safe(company_id, user, tables, relations)
            stale = self._stale(company_id, tables)
            self._snapshots.take(company_id, user)
            try:
                summaries = [
                    self._cleaning.build_silver(company_id, user, info.id) for info in stale
                ]
                model = self._gold.status(company_id)
                if not any(problem.blocking for problem in model.problems):
                    model = self._gold.build(company_id, user, stock_date)
            except BaseException:
                self._snapshots.restore(company_id, user, "apply_failed")
                raise
            self._snapshots.finish(company_id, user)
            return ApplyResult(tables=summaries, model=model)

    def _accept_safe(
        self,
        company_id: str,
        user: str,
        tables: list[TableInfo],
        relations: list[RelationStatus],
    ) -> None:
        """Save as the user's decisions the fixes that lose nothing and the sure connections.

        Each one goes to the audit log like any other decision, and can be undone.
        """
        accept = DecisionRequest(action=Action.ACCEPT)
        decisions = [
            TableDecision(table_id=info.id, finding_id=card.finding.id, request=accept)
            for info in tables
            for card in safe_cards(self._cleaning.diagnose(company_id, info.id))
        ]
        self._cleaning.decide_many(company_id, user, decisions)
        for item in relations:
            if is_sure(item):
                ends = item.relation.model_dump(
                    include={"left_table", "left_column", "right_table", "right_column"}
                )
                self._gold.decide_relation(company_id, user, RelationRequest(**ends, accepted=True))

    def can_undo(self, company_id: str) -> bool:
        """Whether the last apply can still be undone."""
        return self._snapshots.can_restore(company_id)

    def undo(self, company_id: str, user: str) -> None:
        """Go back to how things were before the last apply. Decisions are kept."""
        with self._locks[company_id]:
            if not self.can_undo(company_id):
                raise NothingToUndoError
            self._snapshots.restore(company_id, user, "apply_undone")

    def _token(
        self, company_id: str, tables: list[TableInfo], relations: list[RelationStatus]
    ) -> str:
        parts = [f"{info.id}:{self._cleaning.signature(company_id, info)}" for info in tables]
        for item in relations:
            link = item.relation
            ends = (link.left_table, link.left_column, link.right_table, link.right_column)
            parts.append(f"{ends}:{item.accepted}")
        return hashlib.sha256("\n".join(sorted(parts)).encode()).hexdigest()

    def _kind(self, company_id: str, info: TableInfo) -> str | None:
        return self._cleaning.report(company_id, info).kind.kind

    def _tables(self, company_id: str) -> list[TableInfo]:
        """The newest table of each kind, every month of sales and expenses (they all join
        the model), plus everything in the last file."""
        tables = self._uploads.list_tables(company_id)
        if not tables:
            return []
        wanted = {info.id for info in self._gold.questions(company_id).tables}
        for kind, same in self._gold.tables_by_kind(company_id).items():
            if kind in MONTHLY_KINDS:
                wanted |= {info.id for info in same}
        last_file = tables[-1].file_id
        return [info for info in tables if info.id in wanted or info.file_id == last_file]

    def _stale(self, company_id: str, tables: list[TableInfo]) -> list[TableInfo]:
        """Tables whose clean version is missing or doesn't match the decisions.

        Older months already applied count too: if a decision about one of them changed,
        the model that joins them would be stuck until it is cleaned again.
        """
        built = self._cleaning.built_signatures(company_id)
        wanted = {info.id for info in tables}
        return [
            info
            for info in self._uploads.list_tables(company_id)
            if (info.id in wanted or info.id in built)
            and built.get(info.id) != self._cleaning.signature(company_id, info)
        ]
