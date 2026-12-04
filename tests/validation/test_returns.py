"""A return is not a mistake: quantity and total both negative, at a normal price."""

from pathlib import Path

import pytest

from dataguia.container import Container
from dataguia.settings import Settings
from dataguia.validation import FindingCode

HEADER = "Fecha,Factura,Producto,Cantidad,Precio,Total\n"
SALES = "".join(f"{day:02d}/03/2026,F{day},Arroz,2,1.50,3.00\n" for day in range(1, 25))


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


def _codes(container: Container, extra: str) -> dict[FindingCode, int]:
    table = container.uploads.load("acme", "ana", "v.csv", (HEADER + SALES + extra).encode())
    diagnosis = container.cleaning.diagnose("acme", table.tables[0].id)
    return {c.finding.code: c.finding.affected_rows for c in diagnosis.cards}


def test_a_return_is_recognized_and_not_asked(container: Container) -> None:
    codes = _codes(container, "25/03/2026,NC1,Arroz,-1,1.50,-1.50\n")
    assert FindingCode.NUMBER_NEGATIVE not in codes
    assert codes[FindingCode.RETURNS_FOUND] == 1


def test_a_negative_quantity_alone_is_still_asked(container: Container) -> None:
    """A positive total with a negative quantity doesn't add up: it may be a mistake."""
    codes = _codes(container, "25/03/2026,F99,Arroz,-1,1.50,1.50\n")
    assert codes[FindingCode.NUMBER_NEGATIVE] == 1
    assert FindingCode.RETURNS_FOUND not in codes


def test_the_notice_asks_for_nothing(container: Container) -> None:
    table = container.uploads.load(
        "acme", "ana", "v.csv", (HEADER + SALES + "25/03/2026,NC1,Arroz,-1,1.50,-1.50\n").encode()
    )
    cards = container.cleaning.diagnose("acme", table.tables[0].id).cards
    notice = next(c for c in cards if c.finding.code is FindingCode.RETURNS_FOUND)
    assert notice.finding.options == []
    assert not notice.finding.needs_question
