"""Gathers a company's tables and asks the advisor."""

from dataguia.advisor.models import Advice, AdvisorConfig, AdvisorTable
from dataguia.advisor.recommendations import recommend
from dataguia.advisor.relations import find_relations
from dataguia.modeling.cleaning import CleaningService
from dataguia.storage.uploads import TableInfo, UploadService


class AdvisorService:
    """Advice for a company. Only reads; works without AI."""

    def __init__(
        self, uploads: UploadService, cleaning: CleaningService, config: AdvisorConfig
    ) -> None:
        self._uploads = uploads
        self._cleaning = cleaning
        self._config = config
        self._last: tuple[tuple[str, tuple[str, ...]], Advice] | None = None

    def advise(self, company_id: str) -> Advice:
        """Say how the company's tables connect and what else is worth uploading."""
        infos = self._uploads.list_tables(company_id)
        # Bronze never changes, so the same tables always give the same advice.
        key = (company_id, tuple(info.id for info in infos))
        # Read once and return a local value: another request, maybe of another company,
        # can replace the memory at any moment.
        last = self._last
        if last is not None and last[0] == key:
            return last[1]
        advice = self._calculate(company_id, infos)
        self._last = (key, advice)
        return advice

    def _calculate(self, company_id: str, infos: list[TableInfo]) -> Advice:
        tables: list[AdvisorTable] = []
        for info in infos:
            report = self._cleaning.report(company_id, info)
            tables.append(
                AdvisorTable(
                    id=info.id,
                    name=info.name,
                    kind=report.kind.kind,
                    profiles=report.columns,
                    data=self._uploads.read_rows(company_id, info.id).columns,
                )
            )
        return Advice(
            kinds=list(dict.fromkeys(t.kind for t in tables if t.kind)),
            relations=find_relations(tables, self._config),
            recommendations=recommend(tables),
        )
