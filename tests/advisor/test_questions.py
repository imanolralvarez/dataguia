"""Questions written by the AI are only shown if the table can answer them."""

import pytest

from dataguia.advisor.questions import answerable_questions

SALES = {"date", "product_code", "customer", "quantity", "price", "total"}
STOCK = {"product_code", "product", "stock", "cost"}

ANSWERABLE = [
    (SALES, "¿Qué producto se vende más?"),
    (SALES, "¿Cuánto vendo cada mes?"),
    (SALES, "¿Qué cliente compra más?"),
    (SALES, "Which product sells the most?"),
    (STOCK, "¿De qué producto quedan menos existencias?"),
    (STOCK, "¿Cuánto cuesta cada producto?"),
    (SALES | {"seller"}, "¿Qué vendedor vende más?"),
    (SALES | {"cost"}, "¿Cuál es mi ganancia por producto?"),
]
NOT_ANSWERABLE = [
    (SALES, "¿Cuántas unidades debo reordenar?"),
    (STOCK, "¿Cuántas unidades debo reordenar?"),
    (STOCK, "How many units should I order?"),
    (SALES, "¿Cuánto inventario me queda?"),
    (SALES, "¿Cuánto stock tengo de cada producto?"),
    (SALES, "¿Cuál es mi ganancia por producto?"),
    (SALES, "What is my profit per product?"),
    (STOCK, "¿Qué producto se vende más?"),
    (STOCK, "¿Qué cliente compra más?"),
    (SALES, "¿Qué vendedor vende más?"),
    (SALES, "¿A qué proveedor le compro más?"),
    (SALES, "¿Cuánto venderé el próximo mes?"),
    (SALES, "How much will I sell next month?"),
    ({"product", "stock"}, "¿Cuánto vendí por mes?"),
]


@pytest.mark.parametrize(("concepts", "question"), ANSWERABLE)
def test_kept(concepts: set[str], question: str) -> None:
    assert answerable_questions([question], concepts) == [question]


@pytest.mark.parametrize(("concepts", "question"), NOT_ANSWERABLE)
def test_removed(concepts: set[str], question: str) -> None:
    assert answerable_questions([question], concepts) == []


def test_the_order_is_kept() -> None:
    questions = ["¿Qué se vende más?", "¿Cuánto debo reordenar?", "¿Cuánto vendo cada mes?"]
    assert answerable_questions(questions, SALES) == [questions[0], questions[2]]
