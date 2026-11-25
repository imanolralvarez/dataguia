"""Unusual numbers: what is normal for the product is not worth a question."""

from dataguia.validation import FindingCode
from tests.validation.helpers import Data, find, validate

CODE = FindingCode.NUMBER_OUTLIER


def _sales(*extra: tuple[str, str, str, str]) -> Data:
    """Forty normal sales of rice, plus the given ones: product, quantity, price, total."""
    rows = []
    for n in range(40):
        quantity, price = n % 4 + 1, 1.4 + n % 3 / 10
        rows.append(("Arroz", str(quantity), f"{price:.2f}", f"{quantity * price:.2f}"))
    rows += extra
    columns = zip(*rows, strict=True)
    return dict(zip(("producto", "cantidad", "precio", "total"), map(list, columns), strict=True))


def _rows(data: Data, column: str) -> set[int]:
    finding = find(validate(data), CODE, column)
    return set() if finding is None else set(finding.rows)


def test_a_total_explained_by_quantity_and_price_is_normal() -> None:
    data = _sales(("Arroz", "8", "5.75", "46.00"))
    assert _rows(data, "total") == set()


def test_a_total_that_does_not_add_up_is_still_reported() -> None:
    data = _sales(("Arroz", "2", "1.50", "300.00"))
    assert _rows(data, "total") == {42}


def test_a_wrong_quantity_is_reported_even_if_the_total_adds_up() -> None:
    data = _sales(("Arroz", "200", "1.50", "300.00"))
    assert _rows(data, "cantidad") == {42}


def test_an_expensive_product_is_not_unusual_for_itself() -> None:
    data = _sales(*[("Nevera", "1", price, price) for price in ("450", "460", "450", "455")])
    assert _rows(data, "precio") == set()


def test_a_price_far_from_what_the_product_costs_is_reported() -> None:
    data = _sales(*[("Nevera", "1", price, price) for price in ("450", "460", "450", "4500")])
    assert _rows(data, "precio") == {45}


def test_a_product_with_too_few_sales_has_no_normal() -> None:
    data = _sales(("Nevera", "1", "450", "450"), ("Nevera", "1", "460", "460"))
    assert _rows(data, "precio") == {42, 43}


def test_the_ratio_is_configurable() -> None:
    data = _sales(*[("Nevera", "1", price, price) for price in ("450", "460", "450", "4500")])
    report = validate(data, outlier_peer_ratio=20)
    assert find(report, CODE, "precio") is None


def test_without_a_product_column_nothing_changes() -> None:
    data: Data = {"precio": [*["1", "2", "3", "2", "1"] * 8, "450", "460", "450", "455"]}
    assert len(_rows(data, "precio")) == 4


def test_two_columns_of_totals_are_never_explained() -> None:
    """With two prices nobody knows which one makes the total."""
    data = _sales(("Arroz", "8", "5.75", "46.00"))
    data["costo"] = ["1"] * 41
    data["precio_unitario"] = data["precio"]
    assert _rows(data, "total") == {42}
