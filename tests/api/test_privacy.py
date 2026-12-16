"""Personal data in the uploaded files: found by column, and never shown."""

from pathlib import Path

from fastapi.testclient import TestClient

from dataguia.api.main import create_app
from dataguia.settings import Settings

WITH_PEOPLE = b"""Fecha,Cliente,Contacto,Producto,Total
15/03/2026,Ana Ruiz,6123-4567,Arroz,5
16/03/2026,Luis Paz,6765-4321,Leche,3
"""
WITHOUT_PEOPLE = b"Fecha,Producto,Total\n15/03/2026,Arroz,5\n"


def test_only_the_names_of_the_personal_columns(tmp_path: Path) -> None:
    client = TestClient(create_app(Settings(data_dir=tmp_path)))
    files = {"acme": WITH_PEOPLE, "otra": WITHOUT_PEOPLE}
    for company, content in files.items():
        url = f"/companies/{company}/files"
        client.post(url, content=content, headers={"X-Filename": "v.csv"})
    response = client.get("/companies/acme/personal-data")
    assert [item["columns"] for item in response.json()] == [["Cliente", "Contacto"]]
    assert "Ana" not in response.text and "6123" not in response.text
    assert client.get("/companies/otra/personal-data").json() == []
