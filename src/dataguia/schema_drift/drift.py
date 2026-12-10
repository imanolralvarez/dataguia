"""The fingerprint of a source (its columns) and what changed between two loads."""

from collections.abc import Sequence

from pydantic import BaseModel

from dataguia.ingestion.models import ColumnName


class Drift(BaseModel):
    """Columns that stopped coming and columns that are new, as the user wrote them."""

    gone: list[str]
    new: list[str]

    @property
    def changed(self) -> bool:
        """Whether the format of the file changed."""
        return bool(self.gone or self.new)


def compare(old: Sequence[ColumnName], new: Sequence[ColumnName]) -> Drift:
    """Compare two loads of the same source by their columns. Order doesn't matter."""
    before = {column.technical: column.original or column.technical for column in old}
    after = {column.technical: column.original or column.technical for column in new}
    return Drift(
        gone=[name for key, name in before.items() if key not in after],
        new=[name for key, name in after.items() if key not in before],
    )
