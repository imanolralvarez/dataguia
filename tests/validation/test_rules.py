"""Each rule has at least one case where it fires and one where it stays quiet."""

import pytest

from dataguia.profiling.table_kind import TableKind
from dataguia.validation import FindingCode as Code
from dataguia.validation import Severity
from tests.validation.helpers import Data, column_after, find, run_sql, validate

FILL = [f"{day:02d}/03/2026" for day in range(13, 29)]


def _days(*extra: str) -> list[str | None]:
    return [*FILL, *FILL, *extra]


# (code, column, data that fires it, data that doesn't)
CASES: list[tuple[Code, str, Data, Data]] = [
    (
        Code.TYPE_CONVERSION,
        "precio",
        {"precio": ["1.5", "2"]},
        {"nombre": ["Ana", "Luis"]},
    ),
    (
        Code.TYPE_MISMATCH,
        "precio",
        {"precio": ["alto", "bajo", "medio"]},
        {"precio": ["1", "2", "3"]},
    ),
    (
        Code.TYPE_UNCLEAR,
        "dato",
        {"dato": ["1"] * 7 + ["x", "y", "z"]},
        {"dato": ["x"] * 9 + ["1"]},
    ),
    (
        Code.DATE_CONVERSION,
        "fecha",
        {"fecha": _days()},
        {"fecha": [None, None]},
    ),
    (
        Code.DATE_MIXED_FORMATS,
        "fecha",
        {"fecha": _days("2026-03-15", "15-mar-26")},
        {"fecha": _days()},
    ),
    (
        Code.DATE_EXCEL_SERIAL,
        "fecha",
        {"fecha": _days("46096")},
        {"fecha": _days()},
    ),
    (
        Code.DATE_IMPOSSIBLE,
        "fecha",
        {"fecha": _days("31/02/2026")},
        {"fecha": _days("28/02/2026")},
    ),
    (
        Code.DATE_FUTURE,
        "fecha",
        {"fecha": _days("15/03/2041")},
        {"fecha": _days("23/11/2026")},
    ),
    (
        Code.DATE_TOO_OLD,
        "fecha",
        {"fecha": _days("15/03/1926")},
        {"fecha": _days("15/03/2001")},
    ),
    (
        Code.DATE_AMBIGUOUS,
        "fecha",
        {"fecha": ["01/02/2026", "03/04/2026"]},
        {"fecha": ["01/02/2026", "13/04/2026"]},
    ),
    (
        Code.DATE_HAS_TIME,
        "fecha",
        {"fecha": _days("2026-03-15 14:30:00")},
        {"fecha": _days()},
    ),
    (
        Code.NUMBER_MIXED_FORMAT,
        "precio",
        {"precio": ["1.50", "2.75", "3,25", "4.00"]},
        {"precio": ["1.50", "2.75", "1,234.00"]},
    ),
    (
        Code.NUMBER_NEGATIVE,
        "cantidad",
        {"cantidad": ["5", "-2", "3"]},
        {"cantidad": ["5", "2", "3"]},
    ),
    (
        Code.RETURNS_FOUND,
        "total",
        {
            "cantidad": ["2", "-1", "3"],
            "precio": ["1.5", "1.5", "1.5"],
            "total": ["3", "-1.5", "4.5"],
        },
        {
            "cantidad": ["2", "1", "3"],
            "precio": ["1.5", "1.5", "1.5"],
            "total": ["3", "1.5", "4.5"],
        },
    ),
    (
        Code.NUMBER_NEGATIVE,
        "precio",
        {"precio": ["5", "-2"]},
        {"saldo_cuenta": ["5", "-2"]},
    ),
    (
        Code.NUMBER_OUTLIER,
        "precio",
        {"precio": ["1", "2", "3", "2", "1"] * 5 + ["9500"]},
        {"precio": ["1", "2", "3", "2", "1"] * 5 + ["4"]},
    ),
    (
        Code.NUMBER_ZERO,
        "precio",
        {"precio": ["1", "2", "3"] * 10 + ["0"]},
        {"cantidad": ["1", "2", "3"] * 10 + ["0"]},
    ),
    (
        Code.TEXT_WHITESPACE,
        "cliente",
        {"cliente": ["Ana ", "Luis"]},
        {"cliente": ["Ana", "Luis"]},
    ),
    (
        Code.TEXT_VARIANTS,
        "ciudad",
        {"ciudad": ["Panamá", "panama", "PANAMA ", "David"]},
        {"ciudad": ["Panamá", "David"]},
    ),
    (
        Code.TEXT_SIMILAR,
        "ciudad",
        {"ciudad": ["Panamá", "Panamá", "Pnamá", "David"]},
        {"ciudad": ["Cliente 1", "Cliente 2", "Cliente 11"]},
    ),
    (
        Code.CATALOG_UNKNOWN,
        "provincia",
        {"provincia": ["Panamá", "Atlántida"]},
        {"provincia": ["panama", "CHIRIQUI", "Coclé"]},
    ),
    (
        Code.CATALOG_UNKNOWN,
        "pais",
        {"pais": ["Panamá", "Narnia"]},
        {"pais": ["Panama", "Costa Rica", "Estados Unidos", "Spain"]},
    ),
    (
        Code.CATALOG_UNKNOWN,
        "moneda",
        {"moneda": ["USD", "XYZ"]},
        {"moneda": ["USD", "pab", "B/."]},
    ),
    (
        Code.DUPLICATE_ROWS,
        "factura",
        {"factura": ["1", "2", "1"], "b": ["x", "y", "x"]},
        {"factura": ["1", "2", "1"], "b": ["x", "y", "z"]},
    ),
    (
        Code.REPEATED_ROWS,
        "a",
        {"a": ["1", "2", "1"], "b": ["x", "y", "x"]},
        {"a": ["1", "2", "1"], "b": ["x", "y", "z"]},
    ),
    (
        Code.TOTAL_ROWS,
        "producto",
        {
            "fecha": ["15/03/2026", "16/03/2026", None],
            "producto": ["Arroz", "Aceite", "SUBTOTAL"],
            "cliente": ["Ana", "Luis", None],
            "total": ["5", "6", "11"],
        },
        {
            "fecha": ["15/03/2026", "16/03/2026"],
            "producto": ["Total Cereal", "Subtotal"],
            "cliente": ["Ana", "Luis"],
            "total": ["5", "6"],
        },
    ),
    (
        Code.DUPLICATE_KEY,
        "id",
        {"id": [f"A{i}" for i in range(40)] + ["A1"], "n": [str(i) for i in range(41)]},
        {"id": ["A1", "A1", "A2", "A2"], "n": ["1", "2", "3", "4"]},
    ),
    (
        Code.EMPTY_KEY,
        "id",
        {"id": [f"A{i}" for i in range(40)] + [None], "n": [str(i) for i in range(41)]},
        {"nota": [f"A{i}" for i in range(40)] + [None], "n": [str(i) for i in range(41)]},
    ),
    (
        Code.TOTAL_LARGER,
        "total",
        {"cantidad": ["1", "2", "1"], "precio": ["2", "2", "2"], "total": ["9", "9", "9"]},
        {"cantidad": ["1", "2", "1"], "precio": ["2", "2", "2"], "total": ["2", "4", "2"]},
    ),
    (
        Code.TAX_IN_TOTAL,
        "total",
        {
            "fecha": ["15/03/2026", "16/03/2026"],
            "cantidad": ["1", "2"],
            "precio": ["2", "3"],
            "itbms": ["0.14", "0.42"],
            "total": ["2.14", "6.42"],
        },
        {
            "fecha": ["15/03/2026", "16/03/2026"],
            "cantidad": ["1", "2"],
            "precio": ["2", "3"],
            "itbms": ["0.14", "0.42"],
            "total": ["2", "6"],
        },
    ),
    (
        Code.COHERENCE_TOTAL,
        "total",
        {
            "cantidad": ["1", "2", "3", "4"],
            "precio": ["2", "2", "2", "2"],
            "total": ["2", "4", "9", "8"],
        },
        {
            "cantidad": ["1", "2", "3", "4"],
            "precio": ["2", "2", "2", "2"],
            "total": ["2", "4", "6", "8"],
        },
    ),
    (
        Code.COHERENCE_DATES,
        "fecha_entrega",
        {
            "fecha_pedido": ["15/03/2026", "20/03/2026"],
            "fecha_entrega": ["16/03/2026", "18/03/2026"],
        },
        {
            "fecha_pedido": ["15/03/2026", "20/03/2026"],
            "fecha_entrega": ["16/03/2026", "20/03/2026"],
        },
    ),
    (
        Code.NEGATIVE_STOCK,
        "existencias",
        {"existencias": ["5", "-1"]},
        {"existencias": ["5", "0"]},
    ),
]
IDS = [f"{code}-{column}" for code, column, _, _ in CASES]


@pytest.mark.parametrize(("code", "column", "bad", "good"), CASES, ids=IDS)
def test_rule_fires(code: Code, column: str, bad: Data, good: Data) -> None:
    finding = find(validate(bad), code, column)
    assert finding is not None
    assert finding.affected_rows > 0
    assert 0 <= finding.confidence <= 1


@pytest.mark.parametrize(("code", "column", "bad", "good"), CASES, ids=IDS)
def test_rule_stays_quiet(code: Code, column: str, bad: Data, good: Data) -> None:
    assert find(validate(good), code) is None


def test_every_code_has_a_case() -> None:
    assert {code for code, *_ in CASES} == set(Code)


# ---------------------------------------------------------------- details


def test_conversion_lists_what_would_become_empty() -> None:
    data: Data = {"precio": ["1.5"] * 18 + ["N/A", "gratis"]}
    finding = find(validate(data), Code.TYPE_CONVERSION)
    assert finding is not None
    option = finding.default_option
    assert option is not None
    assert option.loses == ["N/A", "gratis"]
    assert finding.params["fits"] == 18
    assert finding.params["total"] == 20
    assert [e.value for e in finding.examples] == ["N/A", "gratis"]
    assert finding.examples[0].row == 20
    assert column_after(data, option.sql)[-3:] == [1.5, None, None]


def test_a_column_has_only_one_conversion_card() -> None:
    conversions = {
        Code.TYPE_CONVERSION,
        Code.TYPE_MISMATCH,
        Code.TYPE_UNCLEAR,
        Code.DATE_CONVERSION,
        Code.DATE_MIXED_FORMATS,
        Code.DATE_AMBIGUOUS,
        Code.NUMBER_MIXED_FORMAT,
    }
    for _, _, bad, _ in CASES:
        findings = validate(bad).findings
        for column in bad:
            cards = [f for f in findings if f.code in conversions and column in f.columns]
            assert len(cards) <= 1


def test_codes_are_never_converted_to_numbers() -> None:
    report = validate({"telefono": ["60001234", "60005678"], "sku": ["0012", "0013"]})
    assert find(report, Code.TYPE_CONVERSION) is None


def test_ambiguous_dates_ask_and_offer_both_orders() -> None:
    data: Data = {"fecha": ["01/02/2026", "03/04/2026"]}
    finding = find(validate(data), Code.DATE_AMBIGUOUS)
    assert finding is not None
    assert finding.needs_question
    assert [o.id for o in finding.options] == ["day_first", "month_first"]
    first, second = (column_after(data, o.sql)[0] for o in finding.options)
    assert (first.month, second.month) == (2, 1)


def test_questions_have_no_default_answer() -> None:
    for code in (Code.TYPE_MISMATCH, Code.COHERENCE_TOTAL, Code.NUMBER_NEGATIVE):
        bad = next(bad for c, _, bad, _ in CASES if c is code)
        finding = find(validate(bad), code)
        assert finding is not None
        assert finding.default_option is None


def test_variants_are_proposed_together_and_prefer_the_catalog() -> None:
    data: Data = {"provincia": ["panama"] * 5 + ["PANAMA ", "Panamá"]}
    finding = find(validate(data), Code.TEXT_VARIANTS)
    assert finding is not None
    assert finding.default_option is not None
    assert set(column_after(data, finding.default_option.sql)) == {"Panamá"}


def test_variants_still_unify_after_trimming() -> None:
    data: Data = {"ciudad": ["David", "David", "DAVID "]}
    report = validate(data)
    trim, unify = find(report, Code.TEXT_WHITESPACE), find(report, Code.TEXT_VARIANTS)
    assert trim is not None and trim.default_option is not None
    assert unify is not None and unify.default_option is not None
    steps = [*trim.default_option.sql, *unify.default_option.sql]
    assert set(column_after(data, steps)) == {"David"}


def test_catalog_suggests_the_closest_value() -> None:
    finding = find(validate({"provincia": ["Panamá", "Chirqui"]}), Code.CATALOG_UNKNOWN)
    assert finding is not None
    assert finding.examples[0].suggestion == "Chiriquí"


def test_duplicates_are_shown_side_by_side() -> None:
    data: Data = {"factura": ["1", "2", "1"], "b": ["x", "y", "x"]}
    finding = find(validate(data), Code.DUPLICATE_ROWS)
    assert finding is not None
    assert finding.affected_rows == 1
    assert [e.row for e in finding.examples] == [2, 4]
    assert finding.default_option is not None
    assert not finding.needs_question
    assert run_sql(data, finding.default_option.sql) == [("1", "x"), ("2", "y")]


def test_equal_rows_without_an_invoice_are_a_question() -> None:
    # Two coffees sold the same day look like a copy, but may be two real sales.
    data: Data = {"fecha": ["01/11/2026"] * 3, "producto": ["Café", "Café", "Pan"]}
    report = validate(data)
    assert find(report, Code.DUPLICATE_ROWS) is None
    finding = find(report, Code.REPEATED_ROWS)
    assert finding is not None
    assert finding.needs_question
    assert finding.default_option is None
    assert finding.options[0].id == "drop_duplicates"


def test_total_is_not_checked_when_there_are_discounts() -> None:
    data: Data = {"cantidad": ["1"], "precio": ["2"], "descuento": ["1"], "total": ["1"]}
    assert find(validate(data), Code.COHERENCE_TOTAL) is None


def test_an_order_total_on_every_line_is_a_question() -> None:
    # An online store export: each line repeats the total of the whole order.
    data: Data = {
        "cantidad": ["1", "2", "1", "1"],
        "precio": ["8.5", "12", "29", "8.5"],
        "total": ["32.5", "32.5", "37.5", "37.5"],
    }
    report = validate(data)
    assert find(report, Code.COHERENCE_TOTAL) is None
    finding = find(report, Code.TOTAL_LARGER)
    assert finding is not None
    assert finding.needs_question
    assert finding.default_option is None
    totals = sorted(row[2] for row in run_sql(data, finding.options[0].sql))
    assert totals == ["24.0", "29.0", "8.5", "8.5"]


def test_total_rule_is_dropped_when_most_rows_disagree() -> None:
    data: Data = {"cantidad": ["1", "2"], "precio": ["2", "2"], "total": ["9", "8"]}
    assert find(validate(data), Code.COHERENCE_TOTAL) is None


def test_findings_are_sorted_by_severity() -> None:
    order = list(Severity)
    severities = [order.index(f.severity) for f in validate(CASES[-3][2]).findings]
    assert severities == sorted(severities)


def test_finding_ids_are_stable_and_unique() -> None:
    data = CASES[0][2]
    first = [f.id for f in validate(data).findings]
    assert first == [f.id for f in validate(data).findings]
    assert len(set(first)) == len(first)


# ---------------------------------------------------------------- score and kind


def test_perfect_table_scores_100() -> None:
    report = validate({"id": ["A1", "A2", "A3"], "fecha": ["15/03/2026"] * 3})
    assert report.score.total == 100


def test_score_goes_down_with_each_kind_of_problem() -> None:
    clean: Data = {"ciudad": ["David", "Colón", "Chitré"], "n": ["1", "2", "3"]}
    perfect = validate(clean).score
    empty = validate({**clean, "n": ["1", None, "3"]}).score
    duplicated = validate({k: [*v, v[0]] for k, v in clean.items()}).score
    messy = validate({**clean, "ciudad": ["David ", "Colón", "Chitré"]}).score
    invalid = validate({"n": ["1"] * 19 + ["x"], "m": [str(i) for i in range(20)]}).score
    assert empty.completeness < perfect.completeness
    assert duplicated.uniqueness < perfect.uniqueness
    assert messy.consistency < perfect.consistency
    assert invalid.validity < perfect.validity
    assert all(s.total < perfect.total for s in (empty, duplicated, messy, invalid))


def test_score_weights_must_add_up_to_one() -> None:
    with pytest.raises(ValueError):
        validate({"a": ["x"]}, weight_validity=0.9)


def test_report_includes_profile_and_kind() -> None:
    report = validate({"fecha": ["15/03/2026"], "cliente": ["Ana"], "total": ["5"]})
    assert report.kind.kind is TableKind.SALES
    assert [c.name for c in report.columns] == ["fecha", "cliente", "total"]


TOTAL_LABELS = [
    "SUBTOTAL",
    "Sub-total:",
    "sub total",
    "TOTAL GENERAL",
    "Total",
    "Totales",
    "Gran Total",
    "Grand total",
    "Total enero",
]


@pytest.mark.parametrize("label", TOTAL_LABELS)
def test_every_way_to_write_a_total(label: str) -> None:
    data: Data = {"a": ["x", "y", label], "b": ["1", "2", None], "c": ["1", "2", "3"]}
    assert find(validate(data), Code.TOTAL_ROWS) is not None


@pytest.mark.parametrize("label", ["Totalmente", "Totem", "El total", "Arroz"])
def test_other_words_are_not_totals(label: str) -> None:
    data: Data = {"a": ["x", "y", label], "b": ["1", "2", None], "c": ["1", "2", "3"]}
    assert find(validate(data), Code.TOTAL_ROWS) is None


def test_removing_totals_leaves_the_real_rows() -> None:
    data: Data = {"a": ["x", "TOTAL", "y"], "b": ["1", None, "2"], "c": ["1", "3", "2"]}
    finding = find(validate(data), Code.TOTAL_ROWS)
    assert finding is not None
    assert finding.default_option is not None
    assert run_sql(data, finding.default_option.sql) == [("x", "1", "1"), ("y", "2", "2")]
    assert not finding.default_option.reusable


def test_totals_are_not_reported_again_as_empty_keys() -> None:
    data: Data = {
        "id": [*[f"A{i}" for i in range(40)], None],
        "nombre": [*[f"N{i}" for i in range(40)], "TOTAL"],
        "x": [*["a"] * 40, None],
        "n": [*[str(i) for i in range(40)], "9999"],
    }
    report = validate(data)
    assert find(report, Code.TOTAL_ROWS) is not None
    assert find(report, Code.EMPTY_KEY) is None
    assert find(report, Code.NUMBER_OUTLIER) is None


@pytest.mark.parametrize(
    ("values", "spelling"),
    [
        (["ROSA", "ROSA", "ROSA", "Rosa"], "Rosa"),
        (["rosa", "rosa", "Rosa"], "Rosa"),
        (["ROSA", "ROSA", "rosa"], "ROSA"),
    ],
)
def test_normal_capitals_are_preferred(values: list[str | None], spelling: str) -> None:
    data: Data = {"vendedor": values}
    finding = find(validate(data), Code.TEXT_VARIANTS)
    assert finding is not None
    assert finding.default_option is not None
    assert set(column_after(data, finding.default_option.sql)) == {spelling}


def test_sizes_are_different_products_not_typos() -> None:
    names = ["Camisa lino M"] * 5 + ["Camisa lino L"] * 2 + ["CAM-001-M"] * 5 + ["CAM-001-L"]
    assert find(validate({"producto": names}), Code.TEXT_SIMILAR) is None


def test_a_typo_in_a_long_word_is_still_similar() -> None:
    names = ["Camisa lino M"] * 5 + ["Camisa lnio M"]
    assert find(validate({"producto": names}), Code.TEXT_SIMILAR) is not None
