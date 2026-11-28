import asyncio
from datetime import datetime, timedelta, timezone

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

URL = "http://127.0.0.1:8000/mcp"
DAY = (datetime.now(timezone.utc) + timedelta(days=3)).date().isoformat()


async def call(token, tool, arguments):
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=30) as http:
        async with Client(streamable_http_client(URL, http_client=http)) as client:
            result = await client.call_tool(tool, arguments)
            status = "ERROR" if result.is_error else "OK"
            print(f"[{token}] {tool}: {status} -> {' '.join(b.text for b in result.content)}")


async def main():
    await call("demo-token-spice", "create_booking", {
        "table_id": 1, "guest_name": "Asha", "party_size": 2,
        "starts_at": f"{DAY}T19:00:00+05:30",
    })
    await call("demo-token-spice", "list_bookings", {"date": DAY})
    await call("demo-token-olive", "list_bookings", {"date": DAY})
    await call("demo-token-spice", "create_booking", {
        "table_id": 1, "guest_name": "Ravi", "party_size": 2,
        "starts_at": f"{DAY}T20:00:00+05:30",
    })
    await call("bad-token", "list_bookings", {"date": DAY})


asyncio.run(main())
