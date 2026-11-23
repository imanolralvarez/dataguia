"""The client used by the UI, talking to the real API."""

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from dataguia.api.client import ApiClient, ApiError
from dataguia.api.main import create_app
from dataguia.modeling.decisions import Action, DecisionRequest
from dataguia.settings import Settings


@pytest.fixture
def api(tmp_path: Path) -> Iterator[ApiClient]:
    with TestClient(create_app(Settings(data_dir=tmp_path))) as http:

        def forward(request: httpx.Request) -> httpx.Response:
            response = http.request(
                request.method,
                str(request.url.raw_path, "ascii"),
                content=request.content,
                headers=dict(request.headers),
            )
            return httpx.Response(
                response.status_code, content=response.content, headers=response.headers
            )

        yield ApiClient("http://testserver", transport=httpx.MockTransport(forward))


def test_full_flow(api: ApiClient, fixtures_dir: Path) -> None:
    content = (fixtures_dir / "ventas_sucias.csv").read_bytes()
    result = api.upload("acme", "Ventas año.csv", content)
    assert result.original_name == "Ventas año.csv"
    (table,) = api.list_tables("acme")
    assert len(api.preview_table("acme", table.id).rows) == 20
    card = api.diagnose("acme", table.id).cards[0]
    request = DecisionRequest(action=Action.ACCEPT, remember=True)
    assert api.preview_fix("acme", table.id, card.finding.id, request).deleted_rows == 2
    api.decide("acme", table.id, card.finding.id, request)
    assert api.build_silver("acme", table.id).deleted_rows == 2
    (rule,) = api.list_rules("acme")
    api.delete_rule("acme", rule.id)
    api.undo("acme", table.id, card.finding.id)
    assert "DELETE FROM" in api.audit_sql("acme")
    assert [e.action for e in api.list_audit("acme")][-1] == "decision_undone"


def test_api_errors_keep_their_code(api: ApiClient) -> None:
    with pytest.raises(ApiError) as error:
        api.upload("acme", "x.exe", b"MZ")
    assert error.value.code == "unsupported_extension"


def test_company_id_can_not_change_the_path(api: ApiClient) -> None:
    with pytest.raises(ApiError):
        api.list_tables("../acme/tables?x=")


def _broken(response: httpx.Response | Exception) -> ApiClient:
    def handler(_: httpx.Request) -> httpx.Response:
        if isinstance(response, Exception):
            raise response
        return response

    return ApiClient("http://x", transport=httpx.MockTransport(handler))


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (httpx.ConnectError("down"), "unreachable"),
        (httpx.Response(500, text="<html>"), "unexpected"),
        (httpx.Response(422, json={"detail": []}), "unexpected"),
        (httpx.Response(200, text="not json"), "unexpected"),
    ],
)
def test_failures_become_translatable_codes(
    response: httpx.Response | Exception, code: str
) -> None:
    with pytest.raises(ApiError) as error:
        _broken(response).list_tables("acme")
    assert error.value.code == code
