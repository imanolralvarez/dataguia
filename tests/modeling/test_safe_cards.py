"""Which cards can be accepted together, and how total rows affect the others."""

from pathlib import Path

import pytest

from dataguia.container import Container
from dataguia.modeling.decisions import Action, Card, DecisionRequest, safe_cards
from dataguia.settings import Settings
from dataguia.validation import FindingCode, FixId

COMPANY = "acme"
LOST = ["TOTAL GENERAL"]


@pytest.fixture
def container(tmp_path: Path) -> Container:
    return Container(Settings(data_dir=tmp_path))


@pytest.fixture
def table(container: Container, fixtures_dir: Path) -> str:
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    tables = container.uploads.load(COMPANY, "ana", "abarroteria.xlsx", content).tables
    return next(info.id for info in tables if "ventas" in info.name)


def _card(container: Container, table: str, code: FindingCode) -> Card:
    cards = container.cleaning.diagnose(COMPANY, table).cards
    return next(card for card in cards if card.finding.code is code)


def _loses(card: Card) -> list[str]:
    option = card.finding.default_option
    assert option is not None
    return option.loses


def _decide(container: Container, table: str, code: FindingCode, action: Action) -> None:
    finding = _card(container, table, code).finding.id
    container.cleaning.decide(COMPANY, "ana", table, finding, DecisionRequest(action=action))


def test_dates_are_safe_together_with_the_totals(container: Container, table: str) -> None:
    safe = {card.finding.code for card in safe_cards(container.cleaning.diagnose(COMPANY, table))}
    assert {FindingCode.TOTAL_ROWS, FindingCode.DATE_MIXED_FORMATS} <= safe
    # Alone, accepting the dates would still lose the label of the total.
    assert _loses(_card(container, table, FindingCode.DATE_MIXED_FORMATS)) == LOST


def test_totals_go_first(container: Container, table: str) -> None:
    safe = safe_cards(container.cleaning.diagnose(COMPANY, table))
    assert safe[0].finding.code is FindingCode.TOTAL_ROWS


def test_once_the_totals_are_removed_nothing_is_lost(container: Container, table: str) -> None:
    _decide(container, table, FindingCode.TOTAL_ROWS, Action.ACCEPT)
    assert _loses(_card(container, table, FindingCode.DATE_MIXED_FORMATS)) == []


def test_keeping_the_totals_brings_the_warning_back(container: Container, table: str) -> None:
    _decide(container, table, FindingCode.TOTAL_ROWS, Action.IGNORE)
    diagnosis = container.cleaning.diagnose(COMPANY, table)
    assert FindingCode.DATE_MIXED_FORMATS not in {c.finding.code for c in safe_cards(diagnosis)}
    assert _loses(_card(container, table, FindingCode.DATE_MIXED_FORMATS)) == LOST


def test_undoing_the_totals_warns_about_what_was_already_accepted(
    container: Container, table: str
) -> None:
    _decide(container, table, FindingCode.TOTAL_ROWS, Action.ACCEPT)
    _decide(container, table, FindingCode.DATE_MIXED_FORMATS, Action.ACCEPT)
    totals = _card(container, table, FindingCode.TOTAL_ROWS).finding.id
    container.cleaning.undo(COMPANY, "ana", table, totals)
    card = _card(container, table, FindingCode.DATE_MIXED_FORMATS)
    assert card.decision is not None
    assert _loses(card) == LOST


def test_the_promise_is_kept_in_the_clean_table(container: Container, table: str) -> None:
    for card in safe_cards(container.cleaning.diagnose(COMPANY, table)):
        request = DecisionRequest(action=Action.ACCEPT)
        container.cleaning.decide(COMPANY, "ana", table, card.finding.id, request)
    summary = container.cleaning.build_silver(COMPANY, "ana", table)
    assert summary.emptied_cells == 0


def test_a_real_loss_is_never_safe(container: Container) -> None:
    rows = "\n".join(f"{n % 15 + 13}/0{n % 5 + 1}/2026,A{n},{n}" for n in range(40))
    csv = f"Fecha,SKU,Total\n{rows}\npor definir,A99,9\nTOTAL,,400\n"
    info = container.uploads.load(COMPANY, "ana", "v.csv", csv.encode()).tables[0]
    _decide(container, info.id, FindingCode.TOTAL_ROWS, Action.ACCEPT)
    assert _loses(_card(container, info.id, FindingCode.DATE_CONVERSION)) == ["por definir"]
    safe = safe_cards(container.cleaning.diagnose(COMPANY, info.id))
    assert FindingCode.DATE_CONVERSION not in {card.finding.code for card in safe}


def test_a_value_that_is_also_outside_the_totals_still_counts(container: Container) -> None:
    rows = "\n".join(f"{n % 15 + 13}/0{n % 5 + 1}/2026,A{n},{n}" for n in range(40))
    csv = f"Fecha,SKU,Total\n{rows}\nTOTAL,A98,8\nTOTAL,,400\n"
    info = container.uploads.load(COMPANY, "ana", "v.csv", csv.encode()).tables[0]
    _decide(container, info.id, FindingCode.TOTAL_ROWS, Action.ACCEPT)
    assert _loses(_card(container, info.id, FindingCode.DATE_CONVERSION)) == ["TOTAL"]


# ---------------------------------------------------------------- settled by another answer


def test_the_same_total_is_never_asked_about_twice(container: Container, table: str) -> None:
    """Row 193's total is wrong and also unusual: "is it right?" is asked only once."""
    assert not _card(container, table, FindingCode.COHERENCE_TOTAL).settled
    assert _card(container, table, FindingCode.NUMBER_OUTLIER).settled
    # Leaving that total as it is also answers whether it is unusual.
    _decide(container, table, FindingCode.COHERENCE_TOTAL, Action.IGNORE)
    assert _card(container, table, FindingCode.NUMBER_OUTLIER).settled
    # The other questions still need an answer.
    assert not _card(container, table, FindingCode.TEXT_SIMILAR).settled


def test_an_unusual_quantity_is_still_asked(container: Container) -> None:
    """The question about the total doesn't cover a quantity typed with two zeros too many."""
    rows = "".join(
        f"{i % 28 + 1:02d}/03/2026,A1,{i % 3 + 1},2,{(i % 3 + 1) * 2}\n" for i in range(40)
    )
    content = f"Fecha,SKU,Cantidad,Precio,Total\n{rows}29/03/2026,A1,500,2,4\n"
    info = container.uploads.load(COMPANY, "ana", "ventas.csv", content.encode()).tables[0]
    cards = container.cleaning.diagnose(COMPANY, info.id).cards
    asked = {(c.finding.code, *c.finding.columns) for c in cards if not c.settled}
    assert (FindingCode.COHERENCE_TOTAL, "cantidad", "precio", "total") in asked
    assert (FindingCode.NUMBER_OUTLIER, "cantidad") in asked


def test_a_question_shows_its_whole_row(container: Container, table: str) -> None:
    (example,) = _card(container, table, FindingCode.COHERENCE_TOTAL).finding.examples
    names = {c.technical for c in container.uploads.get_table(COMPANY, table).columns}
    assert set(example.cells) == names
    assert str(example.cells["total"]).strip()
