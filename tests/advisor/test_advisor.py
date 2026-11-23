"""Relations between tables and recommendations, without AI."""

from dataguia.advisor import (
    AdvisorConfig,
    AdvisorTable,
    Cardinality,
    Relation,
    find_relations,
    recommend,
)
from dataguia.profiling.column import profile_column
from dataguia.profiling.table_kind import TableKind, guess_table_kind

Data = dict[str, list[str | None]]
CONFIG = AdvisorConfig()


def _table(name: str, data: Data) -> AdvisorTable:
    return AdvisorTable(
        id=name,
        name=name,
        kind=guess_table_kind(data).kind,
        profiles=[profile_column(c, c.title(), values, 0.9) for c, values in data.items()],
        data=data,
    )


def _relations(*tables: AdvisorTable) -> list[Relation]:
    return find_relations(list(tables), CONFIG)


CODES: list[str | None] = [f"A{i:03d}" for i in range(10)]
SALES: Data = {
    "fecha": ["15/03/2026"] * 20,
    "sku": [*CODES, *CODES],
    "cantidad": ["1"] * 20,
    "total": ["5"] * 20,
}


# ---------------------------------------------------------------- relations


def test_same_name_and_values() -> None:
    stock: Data = {"sku": [*CODES], "existencias": ["5"] * 10}
    (relation,) = _relations(_table("ventas", SALES), _table("inventario", stock))
    assert (relation.left_column, relation.right_column) == ("sku", "sku")
    assert relation.match_ratio == 1.0
    assert relation.cardinality is Cardinality.MANY_TO_ONE
    assert not relation.needs_question


def test_different_names_with_the_same_meaning() -> None:
    stock: Data = {"cod_art": [*CODES], "existencias": ["5"] * 10}
    (relation,) = _relations(_table("ventas", SALES), _table("inventario", stock))
    assert (relation.left_column, relation.right_column) == ("sku", "cod_art")
    assert not relation.same_name


def test_unknown_names_are_found_by_their_values() -> None:
    other: Data = {"xyz": [*CODES], "nota": [f"n{i}" for i in range(10)]}
    relations = _relations(_table("ventas", SALES), _table("otra", other))
    assert [(r.left_column, r.right_column) for r in relations] == [("sku", "xyz")]


def test_partial_match_asks() -> None:
    stock: Data = {"sku": [*CODES[:6], "Z1", "Z2"], "existencias": ["5"] * 8}
    (relation,) = _relations(_table("ventas", SALES), _table("inventario", stock))
    assert relation.match_ratio == 0.6
    assert relation.needs_question
    assert relation.only_left == ["A006", "A007", "A008", "A009"]
    assert relation.only_right == ["Z1", "Z2"]


def test_same_name_without_common_values_is_not_a_relation() -> None:
    stock: Data = {"sku": ["Z1", "Z2", "Z3"], "existencias": ["5"] * 3}
    assert _relations(_table("ventas", SALES), _table("inventario", stock)) == []


def test_numbers_that_happen_to_match_are_not_a_relation() -> None:
    other: Data = {"nota": ["a", "b", "c"], "existencias": ["1", "5", "7"]}
    assert _relations(_table("ventas", SALES), _table("otra", other)) == []


def test_lost_leading_zeros_are_explained() -> None:
    sales: Data = {**SALES, "sku": [f"00{i}" for i in range(10)] * 2}
    stock: Data = {"sku": [str(i) for i in range(10)], "existencias": ["5"] * 10}
    (relation,) = _relations(_table("ventas", sales), _table("inventario", stock))
    assert relation.match_ratio == 1.0
    assert relation.zeros_differ
    assert relation.needs_question


def test_capitals_and_spaces_do_not_matter() -> None:
    people: Data = {"cliente": ["ANA ", "Luis"], "telefono": ["60001234", "60005678"]}
    sales: Data = {"cliente": ["Ana", "luis", "Ana"], "total": ["1", "2", "3"]}
    (relation,) = _relations(_table("ventas", sales), _table("clientes", people))
    assert relation.match_ratio == 1.0


def test_both_sides_repeated() -> None:
    (relation,) = _relations(_table("a", SALES), _table("b", {"sku": [*CODES, *CODES]}))
    assert relation.cardinality is Cardinality.MANY_TO_MANY
    assert relation.needs_question


def test_one_to_many_is_turned_around() -> None:
    stock: Data = {"sku": [*CODES], "existencias": ["5"] * 10}
    (relation,) = _relations(_table("inventario", stock), _table("ventas", SALES))
    assert (relation.left_table, relation.right_table) == ("ventas", "inventario")
    assert relation.cardinality is Cardinality.MANY_TO_ONE


# ---------------------------------------------------------------- recommendations


def test_sales_recommend_inventory_and_say_how_to_connect() -> None:
    advice = {r.kind: r for r in recommend([_table("ventas", SALES)])}
    assert advice[TableKind.INVENTORY].join_column == "Sku"
    assert TableKind.PRODUCTS in advice


def test_missing_join_column_is_said() -> None:
    sales = _table("ventas", {"fecha": ["15/03/2026"], "cliente": ["Ana"], "total": ["5"]})
    advice = {r.kind: r for r in recommend([sales])}
    assert advice[TableKind.INVENTORY].join_column is None
    assert advice[TableKind.CUSTOMERS].join_column == "Cliente"


def test_what_the_user_already_has_is_not_recommended() -> None:
    stock = _table("inventario", {"sku": [*CODES], "existencias": ["5"] * 10})
    kinds = {r.kind for r in recommend([_table("ventas", SALES), stock])}
    assert TableKind.INVENTORY not in kinds
    assert TableKind.SALES not in kinds
    assert TableKind.PURCHASES in kinds


def test_unknown_tables_get_no_recommendation() -> None:
    assert recommend([_table("x", {"a": ["1"], "b": ["2"]})]) == []


def test_each_recommendation_appears_once() -> None:
    advice = recommend([_table("enero", SALES), _table("febrero", SALES)])
    keys = [(r.from_kind, r.kind) for r in advice]
    assert len(keys) == len(set(keys))
