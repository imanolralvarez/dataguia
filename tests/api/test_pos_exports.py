"""What a Panamanian cash register exports goes from upload to «Tus números».

The files are built by ``tests/fixtures/pos/build_pos.py``: the same invented month of
sales in each format, so every format must give the same numbers. The sales are
B/. 94.85 before ITBMS (B/. 2.09 of ITBMS on top): the tax is the DGI's money, not a sale.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from dataguia.api.main import create_app
from dataguia.settings import Settings

POS = Path(__file__).resolve().parents[1] / "fixtures" / "pos"
NET_SALES = 94.85
UNITS = 35
RECEIPTS = 8


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(Settings(data_dir=tmp_path)))


def _upload_and_apply(client: TestClient, *files: str) -> dict[str, float | None]:
    return _apply(client, {name: (POS / name).read_bytes() for name in files})


def _apply(client: TestClient, files: dict[str, bytes]) -> dict[str, float | None]:
    for name, content in files.items():
        headers = {"X-Filename": name}
        response = client.post("/companies/acme/files", content=content, headers=headers)
        assert response.status_code == 201, response.text
    review = client.get("/companies/acme/review").json()
    for table in review["tables"]:
        base = f"/companies/acme/tables/{table['table_id']}/findings"
        for card in table["cards"]:
            finding = card["finding"]
            # Nothing to ask: every card has a fix the app recommends, or is only a note.
            assert not finding["needs_question"], finding
            if any(option["is_default"] for option in finding["options"]):
                url = f"{base}/{finding['id']}/decision"
                assert client.put(url, json={"action": "accept"}).status_code == 204
    for item in review["relations"]:
        relation = item["relation"]
        assert not relation["needs_question"], relation
        keys = ("left_table", "left_column", "right_table", "right_column")
        decision = {key: relation[key] for key in keys} | {"accepted": True}
        assert client.put("/companies/acme/model/relations", json=decision).status_code == 204
    token = client.get("/companies/acme/review").json()["token"]
    body = {"token": token, "stock_date": "2026-11-30"}
    result = client.post("/companies/acme/apply", json=body)
    assert result.status_code == 200, result.text
    current = result.json()["model"]["current"]
    assert current is not None, result.json()["model"]["problems"]
    return {m["id"]: m["value"] for m in current["metrics"]}


def test_loyverse_sales_and_items(client: TestClient) -> None:
    metrics = _upload_and_apply(
        client, "loyverse_recibos_por_articulo.csv", "loyverse_articulos.csv"
    )
    assert metrics["net_sales"] == NET_SALES
    assert metrics["units"] == UNITS
    assert metrics["invoices"] == RECEIPTS
    # Unit cost comes from the items file, not from the line's "Costo de los bienes".
    assert metrics["gross_margin"] == 25.15
    assert metrics["stock_units"] == 142


def test_dgi_issued_documents_excel(client: TestClient) -> None:
    metrics = _upload_and_apply(client, "dgi_documentos_emitidos.xlsx")
    assert metrics["net_sales"] == NET_SALES
    assert metrics["units"] == UNITS
    assert metrics["invoices"] == RECEIPTS


def test_pac_items_with_technical_sheet_names(client: TestClient) -> None:
    metrics = _upload_and_apply(client, "pac_items_ficha_tecnica.csv")
    assert metrics["net_sales"] == NET_SALES
    assert metrics["units"] == UNITS
    assert metrics["invoices"] == RECEIPTS


def test_pac_items_with_the_loyverse_catalog(client: TestClient) -> None:
    """The invoices say what was sold; the cash register's catalog says what is left."""
    metrics = _upload_and_apply(client, "pac_items_ficha_tecnica.csv", "loyverse_articulos.csv")
    assert metrics["net_sales"] == NET_SALES
    assert metrics["gross_margin"] == 25.15
    assert metrics["stock_units"] == 142


def test_only_the_charged_total_leaves_the_itbms_out(client: TestClient) -> None:
    content = (
        b"Fecha,Factura,Producto,Cantidad,Total cobrado,ITBMS\n"
        b"14/11/2026,F-1,Soda 2 L,1,2.25,0.15\n"
        b"15/11/2026,F-2,Arroz 5 lb,2,7.50,0.00\n"
    )
    assert _apply(client, {"ventas.csv": content})["net_sales"] == 9.6


def test_a_plain_total_is_kept_as_it_is(client: TestClient) -> None:
    """Without the system's name for it, a "Total" may or may not carry the ITBMS: no guess."""
    content = (
        b"Fecha,Factura,Producto,Cantidad,Total,ITBMS\n"
        b"14/11/2026,F-1,Soda 2 L,1,2.25,0.15\n"
        b"15/11/2026,F-2,Arroz 5 lb,2,7.50,0.00\n"
    )
    assert _apply(client, {"ventas.csv": content})["net_sales"] == 9.75
