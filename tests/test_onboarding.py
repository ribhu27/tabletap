"""Requirement 5: add a restaurant while the server is running."""

import asyncio
import os
import subprocess
import sys

import asyncpg

from tabletap import admin
from tests.conftest import SPICE_TOKEN, booking_args, call_tool, future_time


async def test_new_restaurant_works_without_restart(urls, server_url):
    token = "test-token-basil"
    start = future_time(12)
    day = {"date": start.date().isoformat()}

    before = await call_tool(server_url, token, "list_bookings", day)
    assert before.is_error

    await call_tool(server_url, SPICE_TOKEN, "create_booking", booking_args(start))

    env = os.environ | {"TABLETAP_ADMIN_URL": urls["admin"]}
    command = [
        sys.executable, "-m", "tabletap.admin", "add", "basil",
        "--name", "Basil Cafe", "--timezone", "Asia/Kolkata",
        "--tables", "2,4", "--token", token,
    ]
    await asyncio.to_thread(subprocess.run, command, env=env, check=True)

    empty = await call_tool(server_url, token, "list_bookings", day)
    assert not empty.is_error
    assert empty.structured_content["result"] == []

    booked = await call_tool(server_url, token, "create_booking", booking_args(start))
    assert not booked.is_error


async def test_removed_restaurant_loses_access_without_restart(urls, server_url):
    day = {"date": "2030-01-01"}
    assert not (await call_tool(server_url, SPICE_TOKEN, "list_bookings", day)).is_error

    conn = await asyncpg.connect(urls["admin"])
    try:
        await admin.remove_restaurant(conn, "spice")
        kept = await conn.fetchval("SELECT to_regclass('r_spice.bookings') IS NOT NULL")
    finally:
        await conn.close()

    assert kept
    assert (await call_tool(server_url, SPICE_TOKEN, "list_bookings", day)).is_error
