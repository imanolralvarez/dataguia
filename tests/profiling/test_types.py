"""Type by majority, type expected by name, column profile and table kind."""

import pytest

from dataguia.profiling.column import profile_column
from dataguia.profiling.concepts import find_concept
from dataguia.profiling.table_kind import TableKind, guess_table_kind
from dataguia.profiling.types import ValueType, vote_type

V = ValueType


@pytest.mark.parametrize(
    ("values", "expected"),
    [
        (["1", "2", "30"], V.INTEGER),
        (["1.5", "2", "3"], V.DECIMAL),
        (["$1.50", "B/. 2.00", "3"], V.CURRENCY),
        (["10%", "20 %"], V.PERCENT),
        (["15/03/2026", "2026-03-16", "17-mar-26"], V.DATE),
        (["Sí", "No", "si"], V.BOOLEAN),
        (["0012", "0013", "1200"], V.CODE),
        (["F-001", "F-002"], V.CODE),
        (["Arroz", "Aceite"], V.TEXT),
        (["6000-1234", "6000-9999"], V.CODE),
    ],
)
def test_majority_type(values: list[str], expected: ValueType) -> None:
    vote = vote_type(values, threshold=0.9)
    assert vote.winner is expected
    assert vote.confidence == 1.0
    assert vote.exceptions == []


def test_exceptions_are_listed_when_over_the_threshold() -> None:
    vote = vote_type(["1"] * 95 + ["N/A", "N/A", "gratis"], threshold=0.9)
    assert vote.winner is V.INTEGER
    assert vote.exceptions == ["N/A", "gratis"]
    assert vote.exception_rows == 3
    assert vote.counts[V.INTEGER] == 95


def test_below_the_threshold_is_unclear() -> None:
    vote = vote_type(["1"] * 70 + ["texto"] * 30, threshold=0.9)
    assert vote.winner is V.TEXT
    assert vote.candidate is V.INTEGER
    assert vote.unclear


def test_threshold_is_configurable() -> None:
    values = ["1"] * 70 + ["texto"] * 30
    assert vote_type(values, threshold=0.6).winner is V.INTEGER


def test_plain_text_is_not_unclear() -> None:
    vote = vote_type(["Arroz"] * 90 + ["5"] * 10, threshold=0.9)
    assert vote.winner is V.TEXT
    assert not vote.unclear


def test_empty_values_do_not_vote() -> None:
    vote = vote_type([None, "", "  ", "5"], threshold=0.9)
    assert vote.winner is V.INTEGER
    assert vote.total == 1


def test_empty_column() -> None:
    vote = vote_type([None, ""], threshold=0.9)
    assert vote.winner is V.TEXT
    assert vote.confidence == 0.0
    assert not vote.unclear


def test_excel_serials_only_count_next_to_real_dates() -> None:
    assert vote_type(["15/03/2026", "16/03/2026", "46096"], threshold=0.9).winner is V.DATE
    assert vote_type(["46096", "46097"], threshold=0.9).winner is V.INTEGER


@pytest.mark.parametrize(
    ("name", "concept", "expected"),
    [
        ("fecha_venta", "date", V.DATE),
        ("sale_date", "date", V.DATE),
        ("fecha_entrega", "delivery_date", V.DATE),
        ("precio", "price", V.DECIMAL),
        ("unit_price", "price", V.DECIMAL),
        ("sku", "product_code", V.CODE),
        ("cod_art", "product_code", V.CODE),
        ("telefono_cliente", "phone", V.CODE),
        ("id_cliente", "customer_id", V.CODE),
        ("cliente", "customer", V.TEXT),
        ("cedula", "national_id", V.CODE),
        ("pagado", "flag", V.BOOLEAN),
        ("cantidad", "quantity", V.DECIMAL),
        ("provincia", "province", V.TEXT),
        ("cajera", "seller", V.TEXT),
        ("cashier", "seller", V.TEXT),
    ],
)
def test_expected_type_by_name(name: str, concept: str, expected: ValueType) -> None:
    found = find_concept(name)
    assert found is not None
    assert (found.name, found.type) == (concept, expected)


@pytest.mark.parametrize("name", ["xyz", "column_3", "fechado", "preciosa"])
def test_unknown_names_expect_nothing(name: str) -> None:
    assert find_concept(name) is None


def test_profile_of_a_numeric_column() -> None:
    profile = profile_column("cantidad", "Cantidad", ["3", "10", None, "3", " "], 0.9)
    assert (profile.rows, profile.nulls, profile.distinct) == (5, 2, 2)
    assert profile.null_ratio == 0.4
    assert (profile.minimum, profile.maximum) == ("3", "10")
    assert profile.top_values[0].value == "3"
    assert profile.top_values[0].count == 2
    assert profile.final_type is V.INTEGER


def test_profile_of_a_date_column_orders_by_date() -> None:
    profile = profile_column("fecha", "Fecha", ["20/01/2026", "05/02/2025"], 0.9)
    assert (profile.minimum, profile.maximum) == ("2025-02-05", "2026-01-20")


def test_codes_stay_as_text_even_if_they_only_have_digits() -> None:
    profile = profile_column("telefono", "Teléfono", ["60001234", "60005678"], 0.9)
    assert profile.vote.winner is V.INTEGER
    assert profile.final_type is V.CODE
    assert not profile.conflicts


def test_name_and_content_can_conflict() -> None:
    profile = profile_column("precio", "Precio", ["alto", "bajo", "medio"], 0.9)
    assert profile.conflicts


@pytest.mark.parametrize(
    ("columns", "kind"),
    [
        (["fecha", "producto", "cantidad", "precio", "total", "cliente"], TableKind.SALES),
        (["sku", "existencias", "ubicacion"], TableKind.INVENTORY),
        (["id_cliente", "nombre", "telefono", "correo"], TableKind.CUSTOMERS),
        (["sku", "producto", "categoria", "costo", "precio"], TableKind.PRODUCTS),
        (["fecha_compra", "proveedor", "sku", "cantidad", "costo"], TableKind.PURCHASES),
        (["fecha", "gasto", "monto"], TableKind.EXPENSES),
        (["date", "product", "quantity", "price", "customer"], TableKind.SALES),
        (["a", "b", "c"], None),
    ],
)
def test_table_kind(columns: list[str], kind: TableKind | None) -> None:
    assert guess_table_kind(columns).kind is kind


def test_order_numbers_are_invoices_whatever_the_header_says() -> None:
    # Online store exports call the order number "Name".
    profile = profile_column("name", "Name", ["#1001", "#1001", "#1002", "# 1003"], 0.9)
    assert profile.concept is not None
    assert profile.concept.name == "invoice"
    names = profile_column("name", "Name", ["Ana", "Luis", "#1002"], 0.9)
    assert names.concept is not None
    assert names.concept.name == "person_name"
