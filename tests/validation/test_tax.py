"""A «Total» that already carries the ITBMS of the next column: asked only if the rows prove it."""

import pytest

from dataguia.validation import Finding, FindingCode, FixId
from tests.validation.helpers import Data, find, run_sql, validate

DAYS = [f"{day:02d}/03/2026" for day in range(13, 29)]


def _sales(**columns: list[str | None]) -> Data:
    """A table of sales, with a date for each row."""
    return {"fecha": list(DAYS[: len(next(iter(columns.values())))]), **columns}


def _found(data: Data, **config: object) -> Finding | None:
    return find(validate(data, **config), FindingCode.TAX_IN_TOTAL)


def _asked(data: Data, **config: object) -> Finding | None:
    """The same, only if the rows are enough to ask about it."""
    finding = _found(data, **config)
    return None if finding is None or finding.only_by_rule else finding


# ---------------------------------------------------------------- the rows prove it


def test_quantity_and_price_prove_it_even_for_cheap_things() -> None:
    finding = _asked(
        _sales(
            cantidad=["1", "3", "2"],
            precio=["0.35", "0.60", "1.10"],
            itbms=["0.02", "0.13", "0.15"],
            total=["0.37", "1.93", "2.35"],
        )
    )
    assert finding is not None
    assert finding.columns == ["total", "itbms"]
    assert (finding.affected_rows, finding.params["proved"]) == (3, 3)
    assert [example.suggestion for example in finding.examples] == ["0.35", "1.80", "2.20"]
    # Only the owner decides: nothing is recommended, so nothing is applied on its own.
    assert finding.needs_question
    assert finding.default_option is None
    assert [option.id for option in finding.options] == [FixId.TAKE_OUT_TAX]


@pytest.mark.parametrize(
    ("tax", "total"),
    [
        (["1.40", "0.70"], ["21.40", "10.70"]),
        (["2.00", "1.00"], ["22.00", "11.00"]),
        (["3.00", "1.50"], ["23.00", "11.50"]),
    ],
    ids=["7 %", "10 %", "15 %"],
)
def test_without_a_price_the_rate_proves_it(tax: list[str | None], total: list[str | None]) -> None:
    assert _asked(_sales(factura=["F1", "F2"], itbms=tax, total=total)) is not None


def test_a_price_that_already_has_the_tax_proves_it_too() -> None:
    data = _sales(
        cantidad=["1", "2"],
        precio=["5.35", "10.70"],
        itbms=["0.35", "1.40"],
        total=["5.35", "21.4"],
    )
    assert _asked(data) is not None


def test_a_tip_inside_does_not_hide_it() -> None:
    data = _sales(
        plato=["Sancocho", "Corvina"],
        precio=["10.00", "9.75"],
        itbms=["0.70", "0.68"],
        propina=["1.00", "0.98"],
        total=["11.70", "11.41"],
    )
    assert _asked(data) is not None


def test_invoices_that_mix_taxed_and_exempt_products() -> None:
    # Rice pays no ITBMS and soap does: in most invoices the tax is less than 7 %.
    finding = _asked(
        _sales(
            factura=[f"F{n}" for n in range(8)],
            itbms=["1.40", "0.21", "0.70", "0.35", "0.14", "0.49", "0.28", "0.84"],
            total=["21.40", "18.21", "10.70", "29.35", "12.64", "31.49", "17.03", "12.84"],
        )
    )
    assert finding is not None
    assert (finding.affected_rows, finding.params["proved"]) == (8, 3)


def test_the_rates_can_be_changed() -> None:
    data = _sales(factura=["F1", "F2"], itbms=["19.00", "9.50"], total=["119.00", "59.50"])
    assert _asked(data) is None
    assert _asked(data, tax_rates=(0.19,)) is not None


# ---------------------------------------------------------------- nothing to ask


@pytest.mark.parametrize("column", ["precio", "factura"])
def test_a_total_before_the_tax_is_right(column: str) -> None:
    data = _sales(**{column: ["5.00", "20.00"]}, itbms=["0.35", "1.40"], total=["5.00", "20.00"])
    assert _found(data) is None


def test_the_first_total_is_the_one_that_counts() -> None:
    """The model adds up the first column that means a total: that is the one to look at."""
    before, tax, after = ["5.00", "20.00"], ["0.35", "1.40"], ["5.35", "21.40"]
    assert _found(_sales(subtotal=before, itbms=tax, total=after)) is None
    assert _asked(_sales(total=after, itbms=tax, subtotal=before)) is not None


@pytest.mark.parametrize("rate", ["7", "0.07", "7%"])
def test_a_rate_is_not_an_amount(rate: str) -> None:
    # A shop where most things cost 1.00: taking 0.07 from every total would look right.
    data = _sales(
        cantidad=["1", "1", "1"],
        precio=["1.00", "1.00", "5.00"],
        itbms=[rate] * 3,
        total=["1.07", "1.07", "5.35"],
    )
    assert _found(data) is None


def test_an_amount_can_look_like_a_rate() -> None:
    # The only taxed sale of the file: 0.15 is 7 % of 2.10, not the 15 % of something.
    data = _sales(factura=["F1", "F2"], itbms=["0.15", "0.00"], total=["2.25", "7.50"])
    assert _asked(data) is not None


def test_only_sales_are_asked() -> None:
    """What a business spent is what it paid, tax included."""
    amounts: Data = {"itbms": ["0.70", "1.40"], "total": ["10.70", "21.40"]}
    assert _found({"fecha": DAYS[:2], "gasto": ["Luz", "Agua"], **amounts}) is None
    assert _found({"fecha_compra": DAYS[:2], "proveedor": ["Ana", "Luis"], **amounts}) is None


def test_rows_that_say_opposite_things_are_not_asked() -> None:
    # Half with the tax inside and half without: no answer would be right for every row.
    data = _sales(
        cantidad=["1", "1", "1", "1"],
        precio=["10.00", "20.00", "30.00", "40.00"],
        itbms=["0.70", "1.40", "2.10", "2.80"],
        total=["10.70", "21.40", "30.00", "40.00"],
    )
    assert _found(data) is None


def test_a_tax_too_big_for_its_row_is_not_inside_it() -> None:
    # The tax of the whole invoice, repeated on each line. Not even an answer about another
    # month may take it out of these totals.
    data = _sales(
        factura=["F1", "F1", "F1"], itbms=["4.20", "4.20", "4.20"], total=["10.00", "45.00", "9.50"]
    )
    assert _found(data) is None


def test_without_tax_there_is_nothing_to_ask() -> None:
    assert _found(_sales(itbms=["0.00", None], total=["10.00", "20.00"])) is None


def test_rows_that_show_nothing_wait_for_an_answer_about_another_month() -> None:
    # Two invoices of rice and soap: the tax is 7 % of neither the total nor what is left.
    data = _sales(factura=["F1", "F2"], itbms=["0.21", "0.35"], total=["18.21", "29.35"])
    assert _asked(data) is None
    finding = _found(data)
    assert finding is not None
    assert (finding.affected_rows, finding.params["proved"]) == (2, 0)


# ---------------------------------------------------------------- the fix


def _totals(data: Data, *codes: FindingCode) -> list[float | None]:
    """The last column, the total, after the fixes."""
    report = validate(data)
    sql = []
    for code in codes:
        finding = find(report, code, "total")
        assert finding is not None
        sql += finding.options[0].sql
    return [None if total is None else float(total) for *_, total in run_sql(data, sql)]


def test_the_fix_takes_out_only_what_each_row_paid() -> None:
    data = _sales(
        itbms=["1.40", "0.00", None, "-0.70", "0.35"],
        total=["21.40", "9.75", "8.00", "-10.70", None],
    )
    # A return stays below zero, and an empty total stays empty.
    assert _totals(data, FindingCode.TAX_IN_TOTAL) == [20, 9.75, 8, -10, None]


@pytest.mark.parametrize("codes", [[FindingCode.TYPE_CONVERSION], []], ids=["read", "text"])
def test_whole_totals_keep_their_cents(codes: list[FindingCode]) -> None:
    """A salon with round prices: a column of whole numbers can't hold 14.02."""
    data = _sales(
        servicio=["Corte", "Tinte", "Boda"],
        itbms=["0.98", "2.94", "78.50"],
        total=["15", "45", "1,200"],
    )
    assert _totals(data, *codes, FindingCode.TAX_IN_TOTAL) == [14.02, 42.06, 1121.5]


def test_whole_totals_say_what_they_lose() -> None:
    # To hold cents the column becomes a number, and a word in it would be erased.
    words: list[str | None] = ["15"] * 11 + ["anulada"]
    finding = _asked(_sales(itbms=["0.98"] * 12, total=words))
    assert finding is not None
    assert finding.options[0].loses == ["anulada"]
