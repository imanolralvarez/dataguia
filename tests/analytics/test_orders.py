"""What to order and how much, and ABC: the rules, then the whole model."""

import datetime as dt
from pathlib import Path

from dataguia.analytics.orders import classify, order_lines
from dataguia.container import Container
from dataguia.modeling.gold_models import GoldConfig
from dataguia.settings import Settings
from tests.modeling.test_gold import SALES, STOCK, _clean, _confirm, _ready


def _abc_rows(amounts: dict[str, float]) -> list[tuple[str, str, float, float]]:
    """Rows as the SQL gives them: best first, with the share of the ones before."""
    total = sum(amounts.values())
    rows, before = [], 0.0
    for key, amount in sorted(amounts.items(), key=lambda item: -item[1]):
        rows.append((key, key.upper(), amount, before / total))
        before += amount
    return rows


def test_few_products_make_most_of_the_money() -> None:
    classes, summary = classify(_abc_rows({"a": 70, "b": 15, "c": 8, "d": 4, "e": 3}))
    # "b" starts at 70 %, still under 80 %: the product that crosses the line counts as A.
    assert classes == {"a": "A", "b": "A", "c": "B", "d": "B", "e": "C"}
    assert summary is not None
    assert (summary.products, summary.a_products, summary.a_share) == (5, 2, 0.85)
    assert summary.a_names == ["A", "B"]


def test_one_product_alone_is_a() -> None:
    classes, summary = classify(_abc_rows({"a": 10}))
    assert classes == {"a": "A"}
    assert summary is not None
    assert summary.a_share == 1


def test_no_sales_no_abc() -> None:
    assert classify([]) == ({}, None)


def test_order_covers_the_days_at_the_recent_pace() -> None:
    # 60 sold in 30 days = 2 a day. 14 days need 28; with 10 in stock, order 18.
    rows = [("k", "Arroz", 10, 60, 1.25)]
    (line,) = order_lines(rows, {"k": "A"}, days=14)
    assert (line.product, line.abc, line.units, line.days_left, line.cost) == (
        "Arroz",
        "A",
        18,
        5.0,
        22.5,
    )


def test_enough_stock_or_no_sales_orders_nothing() -> None:
    rows = [("full", "Lleno", 100, 30, None), ("still", "Quieto", 0, 0, None)]
    assert order_lines(rows, {}, days=14) == []


def test_negative_stock_counts_as_none_and_no_cost_stays_unknown() -> None:
    (line,) = order_lines([("k", "Aceite", -3, 30, None)], {}, days=10)
    assert (line.stock, line.units, line.days_left, line.cost, line.abc) == (0, 10, 0, None, "C")


def test_out_of_stock_first_then_most_important_then_sooner() -> None:
    rows = [
        ("c", "Chicle", 0, 30, None),
        ("a2", "Aceite", 5, 30, None),
        ("a1", "Arroz", 1, 30, None),
        ("b", "Café", 0, 30, None),
    ]
    classes = {"a1": "A", "a2": "A", "b": "B", "c": "C"}
    lines = order_lines(rows, classes, days=14)  # type: ignore[arg-type]
    # Coffee and gum already ran out: those sales are lost today, whatever their class.
    assert [line.product for line in lines] == ["Café", "Chicle", "Arroz", "Aceite"]


def test_the_model_says_what_to_order(tmp_path: Path) -> None:
    container = Container(Settings(data_dir=tmp_path, gold=GoldConfig(order_days=200)))
    _ready(container)
    status = container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    assert status.current is not None
    # Rice: 2 sold (the return doesn't count), 10 in stock: 200 days need 14, order 4.
    # Oil: 1 sold, 4 in stock: 200 days need 7, order 3. Coffee has no stock: nothing.
    orders = [(o.product, o.abc, o.units, o.cost) for o in status.current.orders]
    assert orders == [("Aceite 1 L", "A", 3, 9.0), ("Arroz 5 lb", "A", 4, 4.0)]
    abc = status.current.abc
    assert abc is not None
    # "Varios" has no code: it can't be ordered or ranked.
    assert (abc.products, abc.a_products) == (3, 3)


def test_a_product_nobody_counted_is_not_called_out_of_stock(tmp_path: Path) -> None:
    """An empty cell in the inventory is a count that is missing, not zero units."""
    container = Container(Settings(data_dir=tmp_path, gold=GoldConfig(order_days=200)))
    _clean(container, "ventas.csv", SALES.encode())
    _clean(container, "inventario.csv", STOCK.replace("1 L,4", "1 L,").encode())
    _confirm(container)
    status = container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    assert status.current is not None
    assert [order.product for order in status.current.orders] == ["Arroz 5 lb"]
    days = next(chart for chart in status.current.charts if chart.id == "days_of_stock")
    assert days.labels == ["Arroz 5 lb"]


def test_default_days_order_nothing_for_slow_products(tmp_path: Path) -> None:
    container = Container(Settings(data_dir=tmp_path))
    _ready(container)
    status = container.gold.build("acme", "ana", stock_date=dt.date(2026, 3, 31))
    assert status.current is not None
    assert status.current.orders == []
