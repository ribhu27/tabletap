"""Requirement 3: a restaurant never sees or changes another restaurant's data."""

import asyncpg
import pytest

from tabletap import bookings
from tabletap.db import find_tenant, tenant_transaction
from tests.conftest import (
    OLIVE_TOKEN,
    SPICE_TOKEN,
    booking_args,
    call_tool,
    future_time,
    text_of,
)


async def test_other_restaurant_cannot_list_or_cancel(server_url):
    start = future_time(12)
    day = {"date": start.date().isoformat()}

    created = await call_tool(server_url, SPICE_TOKEN, "create_booking", booking_args(start))
    assert not created.is_error
    booking_id = created.structured_content["booking_id"]

    seen_by_olive = await call_tool(server_url, OLIVE_TOKEN, "list_bookings", day)
    assert not seen_by_olive.is_error
    assert "Asha" not in text_of(seen_by_olive)
    assert seen_by_olive.structured_content["result"] == []

    stolen = await call_tool(
        server_url, OLIVE_TOKEN, "cancel_booking", {"booking_id": booking_id}
    )
    missing = await call_tool(
        server_url,
        OLIVE_TOKEN,
        "cancel_booking",
        {"booking_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert stolen.is_error
    assert text_of(stolen) == text_of(missing)

    still_there = await call_tool(server_url, SPICE_TOKEN, "list_bookings", day)
    assert [b["booking_id"] for b in still_there.structured_content["result"]] == [booking_id]


@pytest.mark.parametrize("token", [None, "wrong-token"])
async def test_bad_token_is_rejected(server_url, token):
    result = await call_tool(server_url, token, "list_bookings", {"date": "2030-01-01"})
    assert result.is_error
    assert "invalid or missing token" in text_of(result)


async def test_database_blocks_cross_schema_access(urls):
    """Even a query that names another schema is refused by PostgreSQL."""
    async with asyncpg.create_pool(urls["app"]) as pool:
        spice = await find_tenant(pool, SPICE_TOKEN)
        for statement in (
            "SELECT * FROM r_olive.bookings",
            "UPDATE r_olive.bookings SET status = 'cancelled'",
            "SELECT * FROM public.tenants",
        ):
            with pytest.raises(asyncpg.InsufficientPrivilegeError):
                async with tenant_transaction(pool, spice) as conn:
                    await conn.execute(statement)


async def test_server_role_has_no_access_without_switching(urls):
    conn = await asyncpg.connect(urls["app"])
    try:
        with pytest.raises(asyncpg.InsufficientPrivilegeError):
            await conn.fetch("SELECT * FROM r_spice.bookings")
    finally:
        await conn.close()


async def test_reused_connection_does_not_keep_the_last_restaurant(urls):
    start = future_time(12)
    day = start.date().isoformat()

    async with asyncpg.create_pool(urls["app"], min_size=1, max_size=1) as pool:
        spice = await find_tenant(pool, SPICE_TOKEN)
        olive = await find_tenant(pool, OLIVE_TOKEN)
        await bookings.create_booking(pool, spice, 1, "Spice guest", 2, start.isoformat())
        await bookings.create_booking(pool, olive, 1, "Olive guest", 2, start.isoformat())

        for _ in range(10):
            for tenant, guest in ((spice, "Spice guest"), (olive, "Olive guest")):
                rows = await bookings.list_bookings(pool, tenant, day)
                assert [row["guest_name"] for row in rows] == [guest]

        async with pool.acquire() as conn:
            assert await conn.fetchval("SELECT current_user") == "tabletap_app"
            assert "r_" not in await conn.fetchval("SHOW search_path")
