"""Public search and pagination contracts shared by both transports."""

from datetime import date

import pytest

from colacloud import AsyncColaCloud, ColaCloud, ColaCloudError, ValidationError

TOKEN = "opaque+/="


def page(resource, index, next_cursor):
    row = {"permit_number": f"P{index}", "is_active": True}
    if resource == "colas":
        row.update(
            ttb_id=str(index),
            brand_name=None,
            product_type="wine",
            application_status="expired",
            domestic_or_imported="domestic",
        )
    return {
        "data": [row],
        "pagination": {
            "mode": "cursor",
            "per_page": 1,
            "has_more": next_cursor is not None,
            "next_cursor": next_cursor,
        },
        "defaults_applied": {"date_range": False, "date_from": None},
        "search_mode": "ttb_id",
    }


def assert_cursors(httpx_mock):
    params = [r.url.params for r in httpx_mock.get_requests()]
    assert [p["cursor"] for p in params] == ["", TOKEN]
    assert all("page" not in p and p["per_page"] == "1" and p["q"] == "test" for p in params)


@pytest.mark.parametrize("resource", ["colas", "permittees"])
def test_cursor_iteration(httpx_mock, resource):
    httpx_mock.add_response(json=page(resource, 1, TOKEN))
    httpx_mock.add_response(json=page(resource, 2, None))
    with ColaCloud(api_key="test") as client:
        it = getattr(client, resource).iterate(q="test", cursor="", per_page=1)
        assert [item.permit_number for item in it] == ["P1", "P2"]
        assert it.total is None and it.pages is None
    assert_cursors(httpx_mock)


@pytest.mark.parametrize("resource", ["colas", "permittees"])
async def test_async_cursor_iteration(httpx_mock, resource):
    httpx_mock.add_response(json=page(resource, 1, TOKEN))
    httpx_mock.add_response(json=page(resource, 2, None))
    async with AsyncColaCloud(api_key="test") as client:
        it = getattr(client, resource).iterate(q="test", cursor="", per_page=1)
        assert [item.permit_number async for item in it] == ["P1", "P2"]
        assert it.total is None and it.pages is None
    assert_cursors(httpx_mock)


def test_search_metadata_and_resume(httpx_mock):
    httpx_mock.add_response(json=page("colas", 1, TOKEN))
    httpx_mock.add_response(json=page("colas", 2, None))
    with ColaCloud(api_key="test") as client:
        result = client.colas.list(cursor="", q="test", per_page=1)
        assert result.pagination.page is None and result.pagination.next_cursor == TOKEN
        assert result.search_mode == "ttb_id"
        assert result.defaults_applied.date_range is False
        assert result.defaults_applied.date_from is None
        assert result.data[0].application_status == "expired"
        assert result.data[0].domestic_or_imported == "domestic"
        it = client.colas.iterate(cursor=result.pagination.next_cursor, q="test", per_page=1)
        assert [item.ttb_id for item in it] == ["2"]
    assert_cursors(httpx_mock)


async def test_default_window_and_offset(httpx_mock):
    httpx_mock.add_response(
        json={
            "data": [],
            "pagination": {"page": 100, "per_page": 1, "has_more": False, "total": None},
            "defaults_applied": {"date_range": True, "date_from": "2025-12-12"},
        }
    )
    async with AsyncColaCloud(api_key="test") as client:
        result = await client.colas.list(page=100, per_page=1)
        assert result.defaults_applied.date_from == date(2025, 12, 12)
        assert result.search_mode is None
        assert result.pagination.total is None
    params = httpx_mock.get_request().url.params
    assert params["page"] == "100" and "cursor" not in params


@pytest.mark.parametrize("params", [{"cursor": " "}, {"cursor": "", "page": 2}, {"page": 101}])
def test_invalid_page_settings_are_local(httpx_mock, params):
    with ColaCloud(api_key="test") as client:
        for resource in (client.colas, client.permittees):
            with pytest.raises(ValidationError):
                resource.list(**params)
    assert httpx_mock.get_requests() == []


@pytest.mark.parametrize("next_cursor", [None, "", TOKEN])
def test_invalid_continuation_never_restarts_search(httpx_mock, next_cursor):
    bad = page("permittees", 1, next_cursor)
    bad["pagination"]["has_more"] = True
    httpx_mock.add_response(json=bad)
    with ColaCloud(api_key="test") as client, pytest.raises(ColaCloudError, match="cursor"):
        list(client.permittees.iterate(cursor=TOKEN))
    assert len(httpx_mock.get_requests()) == 1


async def test_page_limit_bounds_usage(httpx_mock):
    httpx_mock.add_response(json=page("colas", 1, TOKEN))
    async with AsyncColaCloud(api_key="test") as client:
        results = client.colas.iterate(cursor="", per_page=1, max_pages=1)
        assert [row.ttb_id async for row in results] == ["1"]
    assert len(httpx_mock.get_requests()) == 1


def test_detail_facts(httpx_mock, cola_detail_response):
    facts = {"schema_version": "test", "attributes": {"style": "example"}}
    cola_detail_response["data"]["product_facts"] = facts
    httpx_mock.add_response(json=cola_detail_response)
    with ColaCloud(api_key="test") as client:
        assert client.colas.get("21066001000144").product_facts == facts


def test_numbered_budget_finishes_whole_page(httpx_mock, cola_list_response):
    cola_list_response["data"] *= 2
    cola_list_response["pagination"].update(has_more=True, pages=None, total=None)
    httpx_mock.add_response(json=cola_list_response)
    with ColaCloud(api_key="test") as client:
        assert len(list(client.colas.iterate(per_page=2, max_pages=1))) == 2
    assert len(httpx_mock.get_requests()) == 1


def test_invalid_page_budget_is_local(httpx_mock):
    with ColaCloud(api_key="test") as client, pytest.raises(ValueError, match="max_pages"):
        client.permittees.iterate(max_pages=0)
    assert httpx_mock.get_requests() == []
