"""Reviews every table at once, and applies what the user approved in one go."""

import datetime as dt

from dataguia.modeling.cleaning import CleaningService
from dataguia.modeling.gold import GoldService
from dataguia.modeling.gold_models import GoldBuildInfo
from dataguia.modeling.review_models import ApplyResult, Review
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
        self, uploads: UploadService, cleaning: CleaningService, gold: GoldService
    ) -> None:
        self._uploads = uploads
        self._cleaning = cleaning
        self._gold = gold

    def review(self, company_id: str) -> Review:
        """Gather everything the user has to decide. Only reads."""
        tables = self._tables(company_id)
        questions = self._gold.questions(company_id)
        model = self._gold.status(company_id)
        used = {info.id for info in questions.tables}
        kinds = {self._kind(company_id, info) for info in questions.tables}
        is_current = model.current is not None and not model.outdated
        return Review(
            tables=[self._cleaning.diagnose(company_id, info.id) for info in tables],
            relations=questions.relations,
            stock_table=questions.stock_table,
            stock_date=_known_date(model.current, questions.stock_table),
            unused_tables=[
                info.name
                for info in tables
                if info.id not in used and self._kind(company_id, info) in kinds
            ],
            applied=is_current and bool(tables) and not self._stale(company_id, tables),
        )

    def apply(self, company_id: str, user: str, stock_date: dt.date | None) -> ApplyResult:
        """Create the clean tables that changed, and then the model."""
        stale = self._stale(company_id, self._tables(company_id))
        summaries = [self._cleaning.build_silver(company_id, user, info.id) for info in stale]
        model = self._gold.status(company_id)
        if not any(problem.blocking for problem in model.problems):
            model = self._gold.build(company_id, user, stock_date)
        return ApplyResult(tables=summaries, model=model)

    def _kind(self, company_id: str, info: TableInfo) -> str | None:
        return self._cleaning.report(company_id, info).kind.kind

    def _tables(self, company_id: str) -> list[TableInfo]:
        """The newest table of each kind, plus everything in the last file."""
        tables = self._uploads.list_tables(company_id)
        if not tables:
            return []
        wanted = {info.id for info in self._gold.questions(company_id).tables}
        last_file = tables[-1].file_id
        return [info for info in tables if info.id in wanted or info.file_id == last_file]

    def _stale(self, company_id: str, tables: list[TableInfo]) -> list[TableInfo]:
        """Tables whose clean version is missing or doesn't match the decisions."""
        built = self._cleaning.built_signatures(company_id)
        return [
            info
            for info in tables
            if built.get(info.id) != self._cleaning.signature(company_id, info)
        ]
