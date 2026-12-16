"""Which uploaded columns hold data about people, so the operator can act on it."""

from pydantic import BaseModel

from dataguia.llm.masking import is_sensitive_column
from dataguia.modeling.cleaning import CleaningService
from dataguia.storage.uploads import UploadService


class PersonalColumns(BaseModel):
    """The columns of one table that look personal. Only their names, never a value."""

    table: str
    columns: list[str]


def personal_columns(
    uploads: UploadService, cleaning: CleaningService, company_id: str
) -> list[PersonalColumns]:
    """Look at every table of a company. Tables without personal data are left out."""
    found = []
    for table in uploads.list_tables(company_id):
        data = uploads.read_rows(company_id, table.id)
        names = [
            profile.original or profile.name
            for profile in cleaning.report(company_id, table).columns
            if is_sensitive_column(profile, data.columns[profile.name])
        ]
        if names:
            found.append(PersonalColumns(table=table.name, columns=names))
    return found
