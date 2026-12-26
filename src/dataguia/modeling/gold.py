"""Gold layer: plan the star model, build it, test it and publish it.

The model is built with temporary names, tested, and only then replaces the published
one. If a blocking test fails, the previous model stays exactly as it was.
"""

import datetime as dt
import hashlib
import logging
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field

import duckdb
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker
from sqlglot import exp

from dataguia.advisor.models import AdvisorConfig, AdvisorTable, Relation
from dataguia.advisor.relations import find_relations
from dataguia.analytics.orders import abc_sql, classify, order_lines, order_sql
from dataguia.audit.log import AuditLog
from dataguia.modeling import star
from dataguia.modeling.charts import CHARTS, ChartData
from dataguia.modeling.cleaning import CleaningService
from dataguia.modeling.control import NOTED, check_month, quiet_days, typed_totals
from dataguia.modeling.gold_models import (
    AbcSummary,
    ControlRequest,
    DictionaryEntry,
    GoldBuildInfo,
    GoldConfig,
    MetricValue,
    ModelNotReadyError,
    ModelStatus,
    MonthOverlap,
    MonthRequest,
    OrderLine,
    Problem,
    RelationRequest,
    RelationStatus,
    Source,
)
from dataguia.modeling.metrics import METRICS, MONTHLY
from dataguia.modeling.star import (
    CUSTOMER_CODES,
    CUSTOMER_NAMES,
    DATES_VIEW,
    DIALECT,
    PRODUCT_CODES,
    PRODUCT_NAMES,
    Earlier,
    Entity,
    SourceTable,
    StarSql,
)
from dataguia.profiling.table_kind import TableKind
from dataguia.quality_tests.checks import GoldTests, QualityTest, check_volume, run_tests
from dataguia.schema_drift.drift import compare
from dataguia.schema_drift.months import Span, compatible, overlaps
from dataguia.sql_guard import GuardError, SqlGuard, run_guarded
from dataguia.storage.metadata import (
    GoldBuild,
    MonthDecision,
    NotFoundError,
    RelationDecision,
    SilverBuild,
    SourceFile,
)
from dataguia.storage.uploads import TableInfo, UploadService
from dataguia.storage.workspace import GOLD, ROW_COLUMN, SILVER, Workspace

NEXT = "_next_"
"""Prefix of the tables that are being built."""

_KINDS = (
    TableKind.SALES,
    TableKind.INVENTORY,
    TableKind.PRODUCTS,
    TableKind.CUSTOMERS,
    TableKind.EXPENSES,
)
_FACT_KINDS = (TableKind.SALES, TableKind.INVENTORY, TableKind.EXPENSES)
MONTHLY_KINDS = (TableKind.SALES, TableKind.EXPENSES)
"""Facts that come month after month and add up. Stock is a photo of one day: the newest."""
End = tuple[str, str]

logger = logging.getLogger(__name__)


@dataclass
class _Plan:
    """What can be built now, and what is missing."""

    sources: dict[TableKind, SourceTable] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)
    relations: list[RelationStatus] = field(default_factory=list)
    product: Entity | None = None
    customer: Entity | None = None
    stock: SourceTable | None = None
    signature: str = ""
    months: dict[str, list[str]] = field(default_factory=dict)
    overlaps: list[MonthOverlap] = field(default_factory=list)

    def problem(self, code: str, table: str = "", column: str = "", *, blocking: bool) -> None:
        """Add a problem."""
        self.problems.append(Problem(code=code, blocking=blocking, table=table, column=column))

    @property
    def is_blocked(self) -> bool:
        """Whether something prevents building."""
        return any(problem.blocking for problem in self.problems)


@dataclass(frozen=True)
class ModelQuestions:
    """What the model needs to know, asked before anything is cleaned."""

    tables: list[TableInfo]
    relations: list[RelationStatus]
    stock_table: str | None


def _unused_columns(
    tables: Sequence[SourceTable], codes: tuple[str, ...], names: tuple[str, ...]
) -> set[tuple[str, str | None]]:
    """Columns that won't join these tables: the names if there are codes, or the codes."""
    candidates = [table for table in tables if table.column(*codes, *names)]
    if not candidates:
        return set()
    unused = names if candidates[0].column(*codes) is not None else codes
    return {(table.info.name, table.column(*unused)) for table in candidates}


def _present(*tables: SourceTable | None) -> list[SourceTable]:
    return [table for table in tables if table]


def _ends(relation: Relation) -> frozenset[End]:
    return frozenset(
        {
            (relation.left_table, relation.left_column),
            (relation.right_table, relation.right_column),
        }
    )


class GoldService:
    """Plans, builds and describes the gold layer of a company."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        audit: AuditLog,
        uploads: UploadService,
        cleaning: CleaningService,
        workspace: Callable[[str], Workspace],
        guard: SqlGuard,
        config: GoldConfig,
        advisor_config: AdvisorConfig,
        timeout_seconds: float,
    ) -> None:
        self._sessions = sessions
        self._audit = audit
        self._uploads = uploads
        self._cleaning = cleaning
        self._workspace = workspace
        self._guard = guard
        self._config = config
        self._advisor_config = advisor_config
        self._timeout = timeout_seconds
        self.star = StarSql()
        self._last_relations: tuple[tuple[str, tuple[str, ...]], list[Relation]] | None = None
        self._last_proposals: tuple[tuple[str, tuple[str, ...]], list[Relation]] | None = None

    # ------------------------------------------------------------ status

    def status(self, company_id: str) -> ModelStatus:
        """Say what is ready, what is missing and how the last build went."""
        plan = self._plan(company_id)
        with self._sessions() as session:
            query = (
                select(GoldBuild)
                .where(GoldBuild.company_id == company_id)
                .order_by(GoldBuild.id.desc())
            )
            last = session.scalar(query)
            good = session.scalar(query.where(GoldBuild.published))
            totals = typed_totals(session, company_id)
        current = GoldBuildInfo.model_validate(good.result) if good else None
        return ModelStatus(
            problems=plan.problems,
            relations=plan.relations,
            has_stock=plan.stock is not None,
            build=GoldBuildInfo.model_validate(last.result) if last else None,
            current=current,
            outdated=(last is not None and last.signature != plan.signature)
            or (current is not None and current.lacks_months),
            months=plan.months,
            overlaps=plan.overlaps,
            control=check_month(current, totals, self._cleaning.today()) if current else None,
        )

    def note_control(self, company_id: str, user: str, request: ControlRequest) -> None:
        """Write down what the client's register says a month sold, to compare it."""
        with self._sessions.begin() as session:
            if typed_totals(session, company_id).get(request.month) != request.total:
                self._audit.record(session, company_id, user, NOTED, None, **request.model_dump())

    def decide_relation(self, company_id: str, user: str, request: RelationRequest) -> None:
        """Confirm or reject a connection the app proposed."""
        wanted = frozenset(
            {
                (request.left_table, request.left_column),
                (request.right_table, request.right_column),
            }
        )
        known = [*self.questions(company_id).relations, *self._plan(company_id).relations]
        if not any(_ends(item.relation) == wanted for item in known):
            raise NotFoundError(request.left_table)
        with self._sessions.begin() as session:
            for old in session.scalars(
                select(RelationDecision).where(RelationDecision.company_id == company_id)
            ):
                if {(old.left_table, old.left_column), (old.right_table, old.right_column)} == (
                    wanted
                ):
                    session.delete(old)
            session.add(
                RelationDecision(company_id=company_id, decided_by=user, **request.model_dump())
            )
            self._audit.record(
                session, company_id, user, "relation_decided", None, **request.model_dump()
            )

    def decide_months(self, company_id: str, user: str, request: MonthRequest) -> None:
        """Say whether a newer load replaces the days it shares with an older one."""
        pair = (request.newer_table, request.older_table)
        known = {(o.newer_table, o.older_table) for o in self._plan(company_id).overlaps}
        if pair not in known:
            raise NotFoundError(request.newer_table)
        with self._sessions.begin() as session:
            session.execute(
                delete(MonthDecision).where(
                    MonthDecision.company_id == company_id,
                    MonthDecision.newer_table == request.newer_table,
                    MonthDecision.older_table == request.older_table,
                )
            )
            session.add(
                MonthDecision(company_id=company_id, decided_by=user, **request.model_dump())
            )
            self._audit.record(
                session, company_id, user, "months_decided", None, **request.model_dump()
            )

    def _month_decisions(self, company_id: str) -> dict[tuple[str, str], bool]:
        with self._sessions() as session:
            query = select(MonthDecision).where(MonthDecision.company_id == company_id)
            return {(d.newer_table, d.older_table): d.add for d in session.scalars(query)}

    # ------------------------------------------------------------ questions

    def questions(self, company_id: str) -> ModelQuestions:
        """Connections between the newest tables, found before cleaning them.

        Cleaning can reveal others; ``status`` still reports those.
        """
        sources = {
            kind: self._bronze_source(company_id, tables[-1])
            for kind, tables in self.tables_by_kind(company_id).items()
        }
        key = (company_id, tuple(sorted(source.info.id for source in sources.values())))
        last = self._last_proposals
        if last is not None and last[0] == key:
            found = last[1]
        else:
            found = self._measure_relations(
                company_id,
                sources,
                lambda source: self._uploads.read_rows(company_id, source.info.id).columns,
            )
            self._last_proposals = (key, found)
        sales = sources.get(TableKind.SALES)
        stock = sources.get(TableKind.INVENTORY)
        products = sources.get(TableKind.PRODUCTS)
        customers = sources.get(TableKind.CUSTOMERS) if sales else None
        unused = _unused_columns(_present(sales, products, stock), PRODUCT_CODES, PRODUCT_NAMES)
        unused |= _unused_columns(_present(sales, customers), CUSTOMER_CODES, CUSTOMER_NAMES)
        decided = self._relation_decisions(company_id)
        return ModelQuestions(
            tables=[source.info for source in sources.values()],
            relations=[
                RelationStatus(relation=relation, accepted=decided(relation))
                for relation in found
                if not _ends(relation) <= unused
            ],
            stock_table=stock.info.name if stock else None,
        )

    def _bronze_source(self, company_id: str, info: TableInfo) -> SourceTable:
        types = {column.technical: "VARCHAR" for column in info.columns}
        return SourceTable(info, self._concepts(company_id, info, types), types)

    def _concepts(self, company_id: str, info: TableInfo, types: dict[str, str]) -> dict[str, str]:
        concepts: dict[str, str] = {}
        for profile in self._cleaning.report(company_id, info).columns:
            if profile.concept and profile.name in types:
                concepts.setdefault(profile.concept.name, profile.name)
        return concepts

    def _relation_decisions(self, company_id: str) -> Callable[[Relation], bool | None]:
        """What the user said about a connection.

        An answer given for an older load of the same kind (last month's sales) holds for
        the newer one, through the same columns: the user isn't asked again every month.
        """
        newest = {
            info.name: tables[-1].name
            for tables in self.tables_by_kind(company_id).values()
            for info in tables
        }

        def same(ends: frozenset[End]) -> frozenset[End]:
            return frozenset((newest.get(table, table), column) for table, column in ends)

        with self._sessions() as session:
            query = (
                select(RelationDecision)
                .where(RelationDecision.company_id == company_id)
                .order_by(RelationDecision.decided_at)
            )
            exact: dict[frozenset[End], bool] = {}
            similar: dict[frozenset[End], bool] = {}
            for d in session.scalars(query):
                ends = frozenset({(d.left_table, d.left_column), (d.right_table, d.right_column)})
                exact[ends] = d.accepted
                similar[same(ends)] = d.accepted

        def decided(relation: Relation) -> bool | None:
            ends = _ends(relation)
            return exact[ends] if ends in exact else similar.get(same(ends))

        return decided

    def tables_by_kind(self, company_id: str) -> dict[TableKind, list[TableInfo]]:
        """Every table of each known kind, oldest first."""
        by_kind: dict[TableKind, list[TableInfo]] = {}
        for info in self._uploads.list_tables(company_id):
            kind = self._cleaning.report(company_id, info).kind.kind
            if kind in _KINDS:
                by_kind.setdefault(kind, []).append(info)
        return by_kind

    # ------------------------------------------------------------ plan

    def _plan(self, company_id: str) -> _Plan:
        plan = _Plan()
        builds = self._silver_builds(company_id)
        chosen = self._choose_tables(company_id, plan, builds)
        with self._workspace(company_id).connect() as con:
            for kind, tables in chosen.items():
                source = self._join_months(company_id, con, plan, kind, tables)
                if self._check_source(plan, kind, source):
                    plan.sources[kind] = source
            self._find_relations(company_id, con, plan, builds)
            self._plan_entities(con, plan)
        if not any(kind in plan.sources for kind in _FACT_KINDS) and not plan.is_blocked:
            plan.problem("no_facts", blocking=True)
        decisions = [f"{sorted(_ends(i.relation))}{i.accepted}" for i in plan.relations]
        used = [builds[t.id].build_id for s in plan.sources.values() for t in s.tables]
        months = [f"{o.newer_table}>{o.older_table}:{o.add}" for o in plan.overlaps]
        text = "|".join([*sorted(used), *sorted(decisions), *sorted(months)])
        plan.signature = hashlib.sha256(text.encode()).hexdigest()
        return plan

    def _silver_builds(self, company_id: str) -> dict[str, SilverBuild]:
        with self._sessions() as session:
            query = select(SilverBuild).where(SilverBuild.company_id == company_id)
            return {build.table_id: build for build in session.scalars(query)}

    def _choose_tables(
        self, company_id: str, plan: _Plan, builds: dict[str, SilverBuild]
    ) -> dict[TableKind, list[TableInfo]]:
        """The clean tables of each kind, oldest first: every month of the facts that add
        up, and only the most recent of the rest."""
        chosen: dict[TableKind, list[TableInfo]] = {}
        for kind, tables in self.tables_by_kind(company_id).items():
            clean = [table for table in tables if table.id in builds]
            newest = tables[-1]
            if not clean:
                plan.problem("no_silver", newest.name, blocking=kind in _FACT_KINDS)
                continue
            if clean[-1].id != newest.id:
                plan.problem("newer_not_clean", newest.name, blocking=False)
            used = clean if kind in MONTHLY_KINDS else clean[-1:]
            for table in used:
                if builds[table.id].signature != self._cleaning.signature(company_id, table):
                    plan.problem("silver_outdated", table.name, blocking=True)
            chosen[kind] = used
        return chosen

    def _join_months(
        self,
        company_id: str,
        con: duckdb.DuckDBPyConnection,
        plan: _Plan,
        kind: TableKind,
        tables: list[TableInfo],
    ) -> SourceTable:
        """The newest load, with the older ones that mean the same stacked under it.

        Where a newer load brings days an older one already had, it replaces them until
        the user says both count (two branches, for example).
        """
        newest = self._source(company_id, con, tables[-1])
        if len(tables) < 2:
            return newest
        drift = compare(tables[-2].columns, newest.info.columns)
        for name in drift.gone:
            plan.problem("column_gone", newest.info.name, name, blocking=False)
        for name in drift.new:
            plan.problem("column_new", newest.info.name, name, blocking=False)
        parts: list[SourceTable] = []
        for info in tables[:-1]:
            older = self._source(company_id, con, info)
            if compatible(newest.concepts, newest.types, older.concepts, older.types):
                parts.append(older)
            else:
                plan.problem("month_not_joined", info.name, blocking=False)
        if not parts:
            return newest
        replaced: dict[str, list[tuple[dt.date, dt.date]]] = {}
        decisions = self._month_decisions(company_id)
        for overlap in overlaps(self._spans(con, newest, [*parts, newest])):
            add = decisions.get((overlap.newer, overlap.older))
            plan.overlaps.append(
                MonthOverlap(
                    newer_table=overlap.newer,
                    older_table=overlap.older,
                    first=overlap.first,
                    last=overlap.last,
                    add=add,
                )
            )
            if not add:
                replaced.setdefault(overlap.older, []).append((overlap.first, overlap.last))
        plan.months[kind.value] = [table.info.name for table in [*parts, newest]]
        earlier = tuple(Earlier(p.info, tuple(replaced.get(p.info.name, []))) for p in parts)
        return SourceTable(newest.info, newest.concepts, newest.types, earlier)

    def _spans(
        self, con: duckdb.DuckDBPyConnection, newest: SourceTable, tables: list[SourceTable]
    ) -> list[Span]:
        """First and last day of each load, when the date is a date in all of them."""
        date = newest.column("date", "order_date")
        if date is None or any(table.types.get(date) != "DATE" for table in tables):
            return []
        spans: list[Span] = []
        for table in tables:
            query = exp.select(
                f"MIN({star.quote(date)})", f"MAX({star.quote(date)})", dialect=DIALECT
            ).from_(exp.table_(table.info.name, db=SILVER, quoted=True))
            first, last = self._rows(con, query.sql(DIALECT))[0]
            if isinstance(first, dt.date) and isinstance(last, dt.date):
                spans.append(Span(table.info.name, first, last))
        return spans

    def _source(
        self, company_id: str, con: duckdb.DuckDBPyConnection, info: TableInfo
    ) -> SourceTable:
        query = (
            exp.select("column_name", "data_type")
            .from_("duckdb_columns")
            .where(
                exp.and_(
                    exp.column("schema_name").eq(SILVER), exp.column("table_name").eq(info.name)
                )
            )
        )
        types = {str(r[0]): str(r[1]) for r in self._rows(con, query.sql(DIALECT))}
        return SourceTable(info, self._concepts(company_id, info, types), types)

    @staticmethod
    def _check_source(plan: _Plan, kind: TableKind, source: SourceTable) -> bool:
        """Facts need dates that are dates and numbers that are numbers."""
        numbers: list[str | None] = []
        dates: list[str | None] = []
        match kind:
            case TableKind.SALES:
                amounts = ("quantity", "price", "total", "total_with_tax")
                numbers = [source.column(c) for c in amounts]
                dates = [source.column("date", "order_date")]
                # Without a total, quantity times price; without a quantity either, each
                # row is one sale at its price (a haircut, a dish).
                if not source.column("total", "total_with_tax", "price"):
                    plan.problem("no_total", source.info.name, blocking=True)
                    return False
            case TableKind.INVENTORY:
                numbers = [source.column("stock")]
            case TableKind.EXPENSES:
                numbers = [source.column("total", "price", "cost")]
                dates = [source.column("date")]
            case _:
                return True
        good = True
        for column in numbers:
            if column and not source.is_number(column):
                plan.problem("needs_number", source.info.name, column, blocking=True)
                good = False
        for column in dates:
            if column and source.types[column] != "DATE":
                plan.problem("needs_date", source.info.name, column, blocking=True)
                good = False
        return good

    def _find_relations(
        self,
        company_id: str,
        con: duckdb.DuckDBPyConnection,
        plan: _Plan,
        builds: dict[str, SilverBuild],
    ) -> None:
        """Connections between the clean tables that matter for the model."""
        # The clean tables only change with a new build, so the same builds always give
        # the same relations. The company is part of the key, and only a local value is
        # returned: another request can replace the memory at any moment.
        key = (
            company_id,
            tuple(sorted(builds[t.id].build_id for s in plan.sources.values() for t in s.tables)),
        )
        last = self._last_relations
        if last is not None and last[0] == key:
            found = last[1]
        else:
            found = self._measure_relations(
                company_id, plan.sources, lambda source: self._silver_text(con, source)
            )
            self._last_relations = (key, found)
        decided = self._relation_decisions(company_id)
        plan.relations = [
            RelationStatus(relation=relation, accepted=decided(relation)) for relation in found
        ]

    def _measure_relations(
        self,
        company_id: str,
        sources: dict[TableKind, SourceTable],
        read: Callable[[SourceTable], dict[str, list[str | None]]],
    ) -> list[Relation]:
        tables = [
            AdvisorTable(
                id=source.info.id,
                name=source.info.name,
                kind=kind,
                profiles=[
                    p
                    for p in self._cleaning.report(company_id, source.info).columns
                    if p.name in source.types
                ],
                data=read(source),
            )
            for kind, source in sources.items()
            if kind is not TableKind.EXPENSES
        ]
        useful = {*PRODUCT_CODES, *PRODUCT_NAMES, *CUSTOMER_CODES, *CUSTOMER_NAMES}
        columns = {
            (source.info.name, column)
            for source in sources.values()
            for concept, column in source.concepts.items()
            if concept in useful
        }
        return [
            relation
            for relation in find_relations(tables, self._advisor_config)
            if _ends(relation) <= columns
        ]

    def _silver_text(
        self, con: duckdb.DuckDBPyConnection, source: SourceTable
    ) -> dict[str, list[str | None]]:
        names = [name for name in source.types if name != ROW_COLUMN]
        query = exp.select(
            *(f"CAST({star.quote(name)} AS VARCHAR)" for name in names), dialect=DIALECT
        ).from_(star.silver(source))
        rows = self._rows(con, query.sql(DIALECT))
        return {
            name: [None if r[i] is None else str(r[i]) for r in rows]
            for i, name in enumerate(names)
        }

    def _plan_entities(self, con: duckdb.DuckDBPyConnection, plan: _Plan) -> None:
        sales = plan.sources.get(TableKind.SALES)
        stock = plan.sources.get(TableKind.INVENTORY)
        products = plan.sources.get(TableKind.PRODUCTS)
        customers = plan.sources.get(TableKind.CUSTOMERS)
        catalogs = [table for table in (products, stock) if table]
        plan.product = self._entity(
            con, plan, sales, catalogs, PRODUCT_CODES, PRODUCT_NAMES, required=True
        )
        if plan.product and stock and stock in plan.product.members:
            plan.stock = stock
        # Customers without sales are not part of the star.
        if sales:
            plan.customer = self._entity(
                con,
                plan,
                sales,
                [customers] if customers else [],
                CUSTOMER_CODES,
                CUSTOMER_NAMES,
                required=False,
            )

    def _entity(
        self,
        con: duckdb.DuckDBPyConnection,
        plan: _Plan,
        base: SourceTable | None,
        catalogs: Sequence[SourceTable],
        codes: tuple[str, ...],
        names: tuple[str, ...],
        *,
        required: bool,
    ) -> Entity | None:
        """Join the tables that describe the same thing, only through confirmed relations."""
        candidates = [t for t in [base, *catalogs] if t and t.column(*codes, *names)]
        if not candidates:
            return None
        first, *others = candidates
        by_code = first.column(*codes) is not None
        concepts = codes if by_code else names
        # Connections through the other kind of column will never be used: don't ask.
        unused = _unused_columns(candidates, codes, names)
        plan.relations = [i for i in plan.relations if not _ends(i.relation) <= unused]
        members = [first]
        strip = False
        for other in others:
            links = [
                item
                for item in plan.relations
                for member in members
                if _ends(item.relation)
                == {
                    (member.info.name, member.column(*concepts)),
                    (other.info.name, other.column(*concepts)),
                }
            ]
            if not links:
                plan.problem("relation_missing", other.info.name, blocking=False)
                continue
            link = links[0]
            if link.accepted is None:
                plan.problem("relation_pending", other.info.name, blocking=False)
            elif link.accepted:
                if link.relation.zeros_differ and self._zeros_collide(
                    con, [*members, other], concepts, names if by_code else ()
                ):
                    plan.problem("zeros_collide", other.info.name, blocking=False)
                    continue
                strip = strip or link.relation.zeros_differ
                members.append(other)
        if by_code is False and not required and len(members) > 1:
            plan.problem("joined_by_name", first.info.name, blocking=False)
        names_of_catalogs = frozenset(t.info.name for t in catalogs)
        return Entity(members, codes, names, by_code, strip, names_of_catalogs)

    def _zeros_collide(
        self,
        con: duckdb.DuckDBPyConnection,
        tables: Sequence[SourceTable],
        concepts: tuple[str, ...],
        names: tuple[str, ...] = (),
    ) -> bool:
        """Whether ignoring zeros would mix two different codes of the same table.

        Excel often turns some "00123" into 123. When both name the same product,
        they are one code; only codes with different names are kept apart.
        """
        for table in tables:
            column = table.column(*concepts)
            if column is None:
                continue
            full = star.raw_code(column, strip_zeros=False)
            short = star.raw_code(column, strip_zeros=True)
            name = table.column(*names) if names else None
            # Codes that only differ by zeros, and (if known) don't share a name.
            different = f"COUNT(DISTINCT {star.name_key(name)}) > 1" if name else "TRUE"
            query = exp.select("COUNT(*)").from_(
                exp.select(f"{short} AS short", dialect=DIALECT)
                .from_(star.silver(table))
                .group_by("short")
                .having(f"COUNT(DISTINCT {full}) > 1 AND {different}", dialect=DIALECT)
                .subquery()
            )
            if self._number(con, query):
                return True
        return False

    # ------------------------------------------------------------ build

    def build(self, company_id: str, user: str, stock_date: dt.date | None = None) -> ModelStatus:
        """Build, test and publish the model."""
        plan = self._plan(company_id)
        if plan.is_blocked:
            raise ModelNotReadyError
        day = None
        if plan.stock:
            day = stock_date or self._cleaning.local_day(plan.stock.info.created_at)
        previous = self._last_rows(company_id)
        try:
            with self._workspace(company_id).connect() as con:
                try:
                    info = self._build(con, plan, day, previous)
                finally:
                    self._drop_tables(con, NEXT)
        except GuardError as exc:
            with self._sessions.begin() as session:
                self._audit.record(session, company_id, user, "gold_failed", error=exc.code.value)
            raise
        self._save(company_id, user, plan, info, day)
        return self.status(company_id)

    def _statements(self, plan: _Plan, day: dt.date | None, prefix: str) -> dict[str, str]:
        """Table -> SQL, in the order they are created. The calendar goes last."""
        sales = plan.sources.get(TableKind.SALES)
        expenses = plan.sources.get(TableKind.EXPENSES)
        sql: dict[str, str] = {}
        if plan.product:
            sql["dim_product"] = self.star.dimension("product", plan.product, prefix)
        if plan.customer:
            sql["dim_customer"] = self.star.dimension("customer", plan.customer, prefix)
        if sales:
            for name in ("seller", "branch"):
                if column := sales.column(name):
                    sql[f"dim_{name}"] = self.star.named_dimension(name, sales, column, prefix)
            sql["fact_sales"] = self.star.fact_sales(sales, plan.product, plan.customer, prefix)
        if plan.stock and plan.product and day:
            sql["fact_stock"] = self.star.fact_stock(plan.stock, plan.product, day, prefix)
        if expenses:
            sql["fact_expenses"] = self.star.fact_expenses(expenses, prefix)
        if self._date_columns(sql, plan):
            sql["dim_date"] = self.star.dim_date(prefix)
        return sql

    @staticmethod
    def _date_columns(tables: dict[str, str], plan: _Plan) -> dict[str, str]:
        """Fact -> its date column."""
        dates: dict[str, str] = {}
        sales = plan.sources.get(TableKind.SALES)
        expenses = plan.sources.get(TableKind.EXPENSES)
        if sales and sales.column("date", "order_date"):
            dates["fact_sales"] = "date"
        if "fact_stock" in tables:
            dates["fact_stock"] = "stock_date"
        if expenses and expenses.column("date"):
            dates["fact_expenses"] = "date"
        return dates

    def _build(
        self,
        con: duckdb.DuckDBPyConnection,
        plan: _Plan,
        day: dt.date | None,
        previous: dict[str, int],
    ) -> GoldBuildInfo:
        self._drop_tables(con, NEXT)
        statements = self._statements(plan, day, NEXT)
        sources = {t.name for source in plan.sources.values() for t in source.tables}
        for table, sql in statements.items():
            if table == "dim_date":
                self._register_calendar(con, self._date_columns(statements, plan))
            safe = self._guard.check_model(sql, sources, {f"{NEXT}{table}"}, {DATES_VIEW})
            run_guarded(con, safe, self._timeout)
        rows = {
            table: self._number(con, exp.select("COUNT(*)").from_(star.gold(table, NEXT)))
            for table in statements
        }
        tests = self._tests(plan, statements)
        results = run_tests(tests, lambda sql: int(float(str(self._rows(con, sql)[0][0] or 0))))
        results += check_volume(rows, previous, self._config)
        published = all(result.passed for result in results if result.blocking)
        dictionary = self._dictionary(con, plan)
        metrics: list[MetricValue] = []
        charts: list[ChartData] = []
        by_month: dict[str, dict[str, float | None]] = {}
        returns: dict[str, float] = {}
        quiet: list[dt.date] = []
        orders: list[OrderLine] = []
        abc: AbcSummary | None = None
        if published:
            self._publish(con, list(statements))
            existing = {f"{e.table}.{e.column}" for e in dictionary}
            metrics = self._metrics(con, existing, plan)
            charts = self._charts(con, existing)
            by_month = self._by_month(con, existing, charts)
            if by_month:
                returns = self._returns(con, by_month)
                quiet = quiet_days(self._sale_days(con, by_month))
            orders, abc = self._orders(con, existing)
        return GoldBuildInfo(
            built_at=dt.datetime.now(dt.UTC),
            published=published,
            stock_date=day,
            tables=rows,
            tests=results,
            metrics=metrics,
            dictionary=dictionary,
            charts=charts,
            by_month=by_month,
            returns=returns,
            quiet_days=quiet,
            orders=orders,
            abc=abc,
        )

    def _orders(
        self, con: duckdb.DuckDBPyConnection, existing: set[str]
    ) -> tuple[list[OrderLine], AbcSummary | None]:
        """What to order and the ABC summary. Like a chart, it never stops publishing."""
        try:
            abc_query = abc_sql(existing)
            classes, abc = classify(self._rows(con, abc_query)) if abc_query else ({}, None)
            order_query = order_sql(existing)
            rows = self._rows(con, order_query) if order_query else []
        except GuardError:
            logger.warning("The order list could not be calculated", exc_info=True)
            return [], None
        return order_lines(rows, classes, self._config.order_days), abc

    def _by_month(
        self, con: duckdb.DuckDBPyConnection, existing: set[str], charts: list[ChartData]
    ) -> dict[str, dict[str, float | None]]:
        """The same metrics for each of the last two months of the sales chart (or the only one)."""
        months = next((chart for chart in charts if chart.id == "sales_by_month"), None)
        if months is None or not months.labels or "fact_sales.date" not in existing:
            return {}
        wanted = [m for m in METRICS if m.id in MONTHLY and m.is_available(existing)]
        result: dict[str, dict[str, float | None]] = {}
        for label in months.labels[-2:]:
            values: dict[str, float | None] = {}
            for metric in wanted:
                value = self._rows(con, metric.sql(month=label))[0][0]
                values[metric.id] = None if value is None else float(str(value))
            result[label] = values
        return result

    def _returns(self, con: duckdb.DuckDBPyConnection, months: Collection[str]) -> dict[str, float]:
        """What was returned each month, below zero."""
        metric = next(metric for metric in METRICS if metric.id == "returns")
        return {m: float(str(self._rows(con, metric.sql(month=m))[0][0])) for m in months}

    def _sale_days(self, con: duckdb.DuckDBPyConnection, months: Collection[str]) -> list[dt.date]:
        """Every day of those months in the file. One in the future is a typing mistake."""
        label = exp.func("strftime", exp.column("date"), exp.Literal.string("%Y-%m"))
        query = exp.select("date").distinct().from_(star.gold("fact_sales"))
        query = query.where(label.isin(*months), "date <= current_date", dialect=DIALECT)
        rows = self._rows(con, query.sql(DIALECT))
        return [day for (day,) in rows if isinstance(day, dt.date)]

    def _register_calendar(self, con: duckdb.DuckDBPyConnection, dates: dict[str, str]) -> None:
        limits: list[dt.date] = []
        for table, column in dates.items():
            query = exp.select(
                f"MIN({star.quote(column)})", f"MAX({star.quote(column)})", dialect=DIALECT
            ).from_(star.gold(table, NEXT))
            limits += [d for d in self._rows(con, query.sql(DIALECT))[0] if isinstance(d, dt.date)]
        first = min(limits, default=self._cleaning.today())
        last = max(limits, default=first)
        # A wrong year such as 0026 must not create a calendar of centuries.
        last = min(last, first + dt.timedelta(days=self._config.max_calendar_days))
        con.register(DATES_VIEW, star.calendar(first, last))

    def _tests(self, plan: _Plan, statements: dict[str, str]) -> list[QualityTest]:
        make = GoldTests(self._config, self._cleaning.today(), NEXT)
        tests: list[QualityTest] = []
        dates = self._date_columns(statements, plan)
        sales = plan.sources.get(TableKind.SALES)
        expenses = plan.sources.get(TableKind.EXPENSES)
        keys: dict[str, list[str]] = {}
        for name in ("product", "customer", "seller", "branch"):
            if f"dim_{name}" not in statements:
                continue
            key = f"{name}_key"
            tests += [
                make.unique(f"dim_{name}", key),
                make.not_null(f"dim_{name}", key, blocking=True),
            ]
            if "fact_sales" in statements:
                keys.setdefault("fact_sales", []).append(name)
            if name == "product" and "fact_stock" in statements:
                keys.setdefault("fact_stock", []).append(name)
        for fact, names in keys.items():
            for name in names:
                tests.append(make.relationship(fact, f"{name}_key", f"dim_{name}", f"{name}_key"))
        for fact, column in dates.items():
            tests += [
                make.relationship(fact, column, "dim_date", "date"),
                make.not_null(fact, column, blocking=False),
                make.date_range(fact, column),
                make.fresh(fact, column),
            ]
        if sales:
            tests += [
                make.same_rows("fact_sales", sales),
                make.not_null("fact_sales", "total", blocking=False),
            ]
            if total := sales.column("total"):
                tip = "CASE WHEN tip_in_total THEN tip END" if sales.column("tip") else None
                tests.append(make.same_total("fact_sales", "total", sales, total, tip))
        if plan.stock and "fact_stock" in statements:
            column = plan.stock.concepts["stock"]
            tests += [
                make.same_rows("fact_stock", plan.stock),
                make.same_total("fact_stock", "stock", plan.stock, column),
                make.non_negative("fact_stock", "stock"),
            ]
        if expenses and (amount := expenses.column("total", "price", "cost")):
            tests += [
                make.same_rows("fact_expenses", expenses),
                make.same_total("fact_expenses", "amount", expenses, amount),
            ]
        for name, entity in (("product", plan.product), ("customer", plan.customer)):
            for member in entity.members if entity else []:
                if entity and (test := make.one_name(entity, member, name)):
                    tests.append(test)
        return tests

    def _publish(self, con: duckdb.DuckDBPyConnection, tables: Sequence[str]) -> None:
        """Replace the whole model at once."""
        con.begin()
        try:
            self._drop_tables(con, "")
            for table in tables:
                old = star.gold(table, NEXT).sql(DIALECT)
                new = exp.to_identifier(table, quoted=True).sql(DIALECT)
                run_guarded(con, f"ALTER TABLE {old} RENAME TO {new}", self._timeout)
            con.commit()
        except BaseException:
            con.rollback()
            raise

    def _drop_tables(self, con: duckdb.DuckDBPyConnection, prefix: str) -> None:
        """Drop the unfinished tables (with prefix) or the published ones (without it)."""
        for name in self._gold_tables(con):
            if name.startswith(NEXT) == bool(prefix):
                run_guarded(con, f"DROP TABLE {star.gold(name).sql(DIALECT)}", self._timeout)

    def _gold_tables(self, con: duckdb.DuckDBPyConnection) -> list[str]:
        query = (
            exp.select("table_name")
            .from_("duckdb_tables")
            .where(exp.column("schema_name").eq(GOLD))
        )
        return [str(row[0]) for row in self._rows(con, query.sql(DIALECT))]

    # ------------------------------------------------------------ metrics and lineage

    def _metrics(
        self, con: duckdb.DuckDBPyConnection, existing: set[str], plan: _Plan
    ) -> list[MetricValue]:
        has_cost = plan.product is not None and any(
            (cost := member.column("cost")) and member.is_number(cost)
            for member in plan.product.members
        )
        values: list[MetricValue] = []
        for metric in METRICS:
            if not metric.is_available(existing):
                continue
            if "dim_product.cost" in metric.columns and not has_cost:
                continue
            sql = metric.sql()
            value = self._rows(con, sql)[0][0]
            coverage = None
            if metric.coverage:
                share = self._rows(con, metric.sql(metric.coverage))[0][0]
                # Only worth saying when something is missing.
                known = None if share is None else float(str(share))
                coverage = None if known == 1 else known
            values.append(
                MetricValue(
                    id=metric.id,
                    value=None if value is None else float(str(value)),
                    sql=sql,
                    columns=list(metric.columns),
                    coverage=coverage,
                )
            )
        return values

    def _charts(self, con: duckdb.DuckDBPyConnection, existing: set[str]) -> list[ChartData]:
        """Every chart the model can answer. Empty ones are left out."""
        charts: list[ChartData] = []
        for chart in CHARTS:
            if not chart.is_available(existing):
                continue
            sql = chart.sql()
            left_out_sql = chart.left_out_sql()
            last_day_sql = chart.last_day_sql()
            try:
                rows = [row for row in self._rows(con, sql) if row[1] is not None]
                left_out = self._rows(con, left_out_sql)[0][0] if left_out_sql else None
                last_day = self._rows(con, last_day_sql)[0][0] if last_day_sql else None
            except GuardError:
                # A chart that can't be drawn never stops the numbers from being published.
                logger.warning("Chart %s could not be calculated", chart.id, exc_info=True)
                continue
            if not rows:
                continue
            charts.append(
                ChartData(
                    id=chart.id,
                    kind=chart.kind,
                    money=chart.money,
                    labels=[str(row[0]) for row in rows],
                    values=[float(str(row[1])) for row in rows],
                    sql=sql,
                    left_out=None if left_out is None else float(str(left_out)),
                    last_day=last_day if isinstance(last_day, dt.date) else None,
                )
            )
        return charts

    def _dictionary(self, con: duckdb.DuckDBPyConnection, plan: _Plan) -> list[DictionaryEntry]:
        """Every column of the model and the columns of the files it comes from."""
        query = (
            exp.select("table_name", "column_name", "data_type")
            .from_("duckdb_columns")
            .where(exp.column("schema_name").eq(GOLD))
            .where(f"table_name LIKE '{NEXT}%'", dialect=DIALECT)
            .order_by("table_name", "column_index")
        )
        files = self._file_names(plan)
        return [
            DictionaryEntry(
                table=(name := str(table).removeprefix(NEXT)),
                column=str(column),
                type=str(kind),
                sources=self._lineage(plan, files, name, str(column)),
            )
            for table, column, kind in self._rows(con, query.sql(DIALECT))
        ]

    def _file_names(self, plan: _Plan) -> dict[str, str]:
        with self._sessions() as session:
            ids = {t.file_id for source in plan.sources.values() for t in source.tables}
            query = select(SourceFile).where(SourceFile.id.in_(ids))
            return {file.id: file.original_name for file in session.scalars(query)}

    @staticmethod
    def _lineage(plan: _Plan, files: dict[str, str], table: str, column: str) -> list[Source]:
        sales = plan.sources.get(TableKind.SALES)
        expenses = plan.sources.get(TableKind.EXPENSES)
        entities = {"dim_product": plan.product, "dim_customer": plan.customer}
        origin: list[tuple[SourceTable, tuple[str, ...]]] = []
        product = plan.product
        customer = plan.customer
        if table in entities and (entity := entities[table]):
            key = entity.codes if entity.by_code else entity.names
            concepts = {"code": entity.codes, "name": entity.names}.get(column, (column,))
            if column.endswith("_key") or column == "in_catalog":
                concepts = key
            origin = [(member, concepts) for member in entity.members]
        elif table in ("dim_seller", "dim_branch") and sales:
            origin = [(sales, (table.removeprefix("dim_"),))]
        elif table == "fact_sales" and sales:
            concepts = {
                "date": ("date", "order_date"),
                "product_key": product.codes if product and product.by_code else PRODUCT_NAMES,
                "customer_key": (
                    customer.codes if customer and customer.by_code else CUSTOMER_NAMES
                ),
                "seller_key": ("seller",),
                "branch_key": ("branch",),
                "unit_price": ("price",),
            }.get(column, (column,))
            origin = [(sales, concepts)]
            if column == "tip_in_total":
                origin = [(sales, (part,)) for part in ("total", "price", "tax", "tip")]
            elif column == "total" and not sales.column("total") and sales.column("total_with_tax"):
                origin = [(sales, (part,)) for part in ("total_with_tax", "tax")]
            elif column == "is_return" or (column == "total" and not sales.column("total")):
                parts = ("quantity", "total") if column == "is_return" else ("quantity", "price")
                origin = [(sales, (part,)) for part in parts]
        elif table == "fact_stock" and plan.stock and product:
            keys = product.codes if product.by_code else product.names
            origin = [(plan.stock, keys if column == "product_key" else (column,))]
        elif table == "fact_expenses" and expenses:
            concepts = ("total", "price", "cost") if column == "amount" else (column,)
            origin = [(expenses, concepts)]
        sources: list[Source] = []
        for source, wanted in origin:
            name = source.column(*wanted)
            if name is None:
                continue
            for info in source.tables:
                found = next((c for c in info.columns if c.technical == name), None)
                if found is None:
                    # An older month that didn't have this column.
                    continue
                original = found.original
                sources.append(
                    Source(
                        file=files.get(info.file_id, ""),
                        table=info.name,
                        column=name,
                        original=original,
                    )
                )
        return sources

    # ------------------------------------------------------------ records

    def _last_rows(self, company_id: str) -> dict[str, int]:
        """Rows of the model that is published now."""
        with self._sessions() as session:
            last = session.scalar(
                select(GoldBuild)
                .where(GoldBuild.company_id == company_id, GoldBuild.published)
                .order_by(GoldBuild.id.desc())
            )
            return GoldBuildInfo.model_validate(last.result).tables if last else {}

    def _save(
        self, company_id: str, user: str, plan: _Plan, info: GoldBuildInfo, day: dt.date | None
    ) -> None:
        failed = [f"{t.code}:{t.table}" for t in info.tests if t.blocking and not t.passed]
        with self._sessions.begin() as session:
            session.execute(
                delete(GoldBuild).where(
                    GoldBuild.company_id == company_id, GoldBuild.published.is_(False)
                )
            )
            session.add(
                GoldBuild(
                    company_id=company_id,
                    signature=plan.signature,
                    published=info.published,
                    result=info.model_dump(mode="json"),
                    built_by=user,
                )
            )
            if info.published:
                for table, sql in self._statements(plan, day, "").items():
                    if table == "dim_date":
                        # The calendar is made in memory, so a script can't rebuild it.
                        continue
                    self._audit.record(
                        session,
                        company_id,
                        user,
                        "gold_step",
                        sql,
                        table=table,
                        rows=info.tables[table],
                    )
            self._audit.record(
                session,
                company_id,
                user,
                "gold_built" if info.published else "gold_rejected",
                tables=info.tables,
                failed_tests=failed,
                warnings=[f"{t.code}:{t.table}" for t in info.tests if not t.passed],
            )

    # ------------------------------------------------------------ queries

    def _rows(self, con: duckdb.DuckDBPyConnection, sql: str) -> list[tuple[object, ...]]:
        return run_guarded(con, sql, self._timeout).rows

    def _number(self, con: duckdb.DuckDBPyConnection, query: exp.Select) -> int:
        return int(str(self._rows(con, query.sql(DIALECT))[0][0]))
