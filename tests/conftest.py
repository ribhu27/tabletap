"""Tests use a real PostgreSQL. The tabletap_test database is rebuilt for each test."""

import asyncio
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import asyncpg
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from tabletap import admin

TEST_DB = "tabletap_test"
SPICE_TOKEN = "test-token-spice"
OLIVE_TOKEN = "test-token-olive"


def in_database(url: str, name: str) -> str:
    return urlsplit(url)._replace(path=f"/{name}").geturl()


@pytest.fixture
async def urls():
    """A fresh database containing two restaurants."""
    server_admin = os.environ["TABLETAP_ADMIN_URL"]
    app_url = os.environ["TABLETAP_DATABASE_URL"]

    conn = await asyncpg.connect(server_admin)
    try:
        await conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        old_roles = await conn.fetch(
            "SELECT rolname FROM pg_roles WHERE starts_with(rolname, $1)", f"{TEST_DB}__"
        )
        for row in old_roles:
            await conn.execute(f'DROP ROLE "{row["rolname"]}"')
        await conn.execute(f"CREATE DATABASE {TEST_DB}")
    finally:
        await conn.close()

    result = {
        "admin": in_database(server_admin, TEST_DB),
        "app": in_database(app_url, TEST_DB),
    }
    conn = await asyncpg.connect(result["admin"])
    try:
        await admin.setup(conn, urlsplit(app_url).password)
        await admin.add_restaurant(
            conn, "spice", "Spice Route", "Asia/Kolkata", [2, 4], SPICE_TOKEN
        )
        await admin.add_restaurant(
            conn, "olive", "Olive House", "Europe/London", [2, 4], OLIVE_TOKEN
        )
    finally:
        await conn.close()
    return result


@pytest.fixture
async def server_url(urls):
    """A real server process, so tests go through HTTP like a real client."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    env = os.environ | {"TABLETAP_DATABASE_URL": urls["app"], "TABLETAP_PORT": str(port)}
    process = subprocess.Popen([sys.executable, "-m", "tabletap.server"], env=env)
    try:
        deadline = time.monotonic() + 20
        while True:
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                break
            except OSError:
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("server did not start")
                await asyncio.sleep(0.1)
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        process.terminate()
        process.wait(timeout=10)


async def call_tool(url: str, token: str | None, tool: str, arguments: dict):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
        async with Client(streamable_http_client(url, http_client=http)) as client:
            return await client.call_tool(tool, arguments)


def text_of(result) -> str:
    return " ".join(block.text for block in result.content)


def future_time(hour: int = 18, minute: int = 0) -> datetime:
    day = datetime.now(timezone.utc) + timedelta(days=30)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


def booking_args(starts_at: datetime, table_id: int = 1, guest: str = "Asha") -> dict:
    return {
        "table_id": table_id,
        "guest_name": guest,
        "party_size": 2,
        "starts_at": starts_at.isoformat(),
    }
