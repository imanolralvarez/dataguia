"""Postgres: the metadata of the app, and the business's own database for the model.

The tests that need a real server run when DATAGUIA_TEST_POSTGRES_URL is set, as in
GitHub Actions. The rest run everywhere.
"""

import datetime as dt
import os
import uuid
from pathlib import Path

import polars as pl
import pytest
import sqlalchemy as sa
from pydantic import SecretStr, ValidationError

from dataguia.container import Container
from dataguia.modeling.decisions import Action, DecisionRequest, TableDecision, safe_cards
from dataguia.modeling.gold_models import RelationRequest
from dataguia.settings import Settings
from dataguia.storage.warehouse import (
    WarehouseError,
    WarehouseNotConfiguredError,
    column_type,
    describe,
    schema_for,
)

URL = os.environ.get("DATAGUIA_TEST_POSTGRES_URL")
needs_postgres = pytest.mark.skipif(not URL, reason="needs DATAGUIA_TEST_POSTGRES_URL")
SECRET = "s3cret-pass"


# ---------------------------------------------------------------- without a server


def test_passwords_are_never_shown(tmp_path: Path) -> None:
    url = f"postgresql+psycopg://ana:{SECRET}@db.example:5432/tienda"
    settings = Settings(data_dir=tmp_path, metadata_url=url, warehouse_url=url)
    for shown in (repr(settings), str(settings), settings.model_dump_json()):
        assert SECRET not in shown
    # What the screen may show: where it goes, never the password.
    assert describe(SecretStr(url)) == "db.example:5432/tienda"


def test_only_postgres_can_receive_the_model(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        Settings(data_dir=tmp_path, warehouse_url="sqlite:///x.db")
    with pytest.raises(ValidationError):
        Settings(data_dir=tmp_path, warehouse_url="mysql://a:b@c/d")


def test_without_a_database_it_says_so(tmp_path: Path) -> None:
    container = Container(Settings(data_dir=tmp_path))
    assert container.warehouse.target is None
    with pytest.raises(WarehouseNotConfiguredError):
        container.warehouse.publish("acme", "ana")


def test_each_company_gets_its_own_schema() -> None:
    assert schema_for("mi-empresa") == "dataguia_mi_empresa"
    assert schema_for("a") != schema_for("b")


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (pl.Int64, sa.BigInteger),
        (pl.Float64, sa.Float),
        (pl.Decimal(18, 4), sa.Numeric),
        (pl.Boolean, sa.Boolean),
        (pl.Date, sa.Date),
        (pl.Datetime("us"), sa.DateTime),
        (pl.String, sa.Text),
    ],
)
def test_types_keep_their_meaning(kind: pl.DataType, expected: type) -> None:
    assert isinstance(column_type(kind), expected)


# ---------------------------------------------------------------- with a real server


def _applied(container: Container, company: str, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "abarroteria_realista.xlsx").read_bytes()
    container.uploads.load(company, "ana", "abarroteria.xlsx", content)
    review = container.review.review(company)
    accept = DecisionRequest(action=Action.ACCEPT)
    decisions = [
        TableDecision(table_id=t.table_id, finding_id=c.finding.id, request=accept)
        for t in review.tables
        for c in safe_cards(t)
    ]
    container.cleaning.decide_many(company, "ana", decisions)
    for item in container.review.review(company).relations:
        r = item.relation
        container.gold.decide_relation(
            company,
            "ana",
            RelationRequest(
                left_table=r.left_table,
                left_column=r.left_column,
                right_table=r.right_table,
                right_column=r.right_column,
                accepted=True,
            ),
        )
    token = container.review.review(company).token
    container.review.apply(company, "ana", dt.date(2026, 3, 31), token)


@needs_postgres
def test_the_whole_flow_with_metadata_in_postgres(tmp_path: Path, fixtures_dir: Path) -> None:
    """Decisions, log and model live in Postgres; the numbers are the same."""
    company = f"pg-{uuid.uuid4().hex[:8]}"
    container = Container(Settings(data_dir=tmp_path, metadata_url=URL))
    _applied(container, company, fixtures_dir)
    status = container.gold.status(company)
    assert status.current is not None
    net = next(m.value for m in status.current.metrics if m.id == "net_sales")
    assert net == 2092.2
    actions = {entry.action for entry in container.audit.list(company)}
    assert {"file_loaded", "finding_decided", "applied"} <= actions
    # Another company in the same database sees nothing of this one.
    assert container.audit.list(f"{company}-otra") == []


@needs_postgres
def test_the_model_goes_to_the_business_database(tmp_path: Path, fixtures_dir: Path) -> None:
    company = f"pg-{uuid.uuid4().hex[:8]}"
    container = Container(Settings(data_dir=tmp_path, warehouse_url=URL))
    _applied(container, company, fixtures_dir)
    result = container.warehouse.publish(company, "ana")
    status = container.gold.status(company)
    assert status.current is not None
    assert result.tables == status.current.tables
    engine = sa.create_engine(str(URL))
    with engine.connect() as con:
        rows = con.execute(
            sa.text(f'SELECT COUNT(*), SUM(total) FROM "{result.schema_name}"."fact_sales"')
        ).one()
    assert rows[0] == status.current.tables["fact_sales"]
    assert float(rows[1]) == pytest.approx(2092.2)
    # Sending it again replaces it: never duplicated rows.
    container.warehouse.publish(company, "ana")
    with engine.connect() as con:
        again = con.execute(
            sa.text(f'SELECT COUNT(*) FROM "{result.schema_name}"."fact_sales"')
        ).scalar_one()
    assert again == rows[0]
    assert container.audit.list(company)[-1].action == "warehouse_published"


@needs_postgres
def test_an_unreachable_database_is_a_clear_error(tmp_path: Path, fixtures_dir: Path) -> None:
    company = f"pg-{uuid.uuid4().hex[:8]}"
    wrong = "postgresql+psycopg://nobody:wrong@127.0.0.1:1/none"
    container = Container(Settings(data_dir=tmp_path, warehouse_url=wrong))
    _applied(container, company, fixtures_dir)
    with pytest.raises(WarehouseError) as error:
        container.warehouse.publish(company, "ana")
    assert error.value.code == "warehouse_unreachable"
    assert "wrong" not in str(error.value)
