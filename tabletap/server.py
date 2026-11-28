"""MCP server over Streamable HTTP. Run with: python -m tabletap.server"""

import os
from contextlib import asynccontextmanager
from typing import Any

import asyncpg
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from tabletap import bookings
from tabletap.db import Tenant, find_tenant


@asynccontextmanager
async def lifespan(server: MCPServer):
    async with asyncpg.create_pool(os.environ["TABLETAP_DATABASE_URL"]) as pool:
        yield pool


mcp = MCPServer("tabletap", lifespan=lifespan)


async def run_for_tenant(ctx: Context, operation, *args):
    """Identify the restaurant from the token, then run the operation for it.

    The restaurant is never a tool argument, so the model cannot choose it.
    """
    pool = ctx.request_context.lifespan_context
    scheme, _, token = (ctx.headers or {}).get("authorization", "").partition(" ")

    tenant: Tenant | None = None
    if scheme.lower() == "bearer" and token:
        tenant = await find_tenant(pool, token)
    if tenant is None:
        raise ToolError("invalid or missing token")

    try:
        return await operation(pool, tenant, *args)
    except bookings.BookingError as error:
        raise ToolError(str(error)) from None


@mcp.tool()
async def list_bookings(date: str, ctx: Context) -> list[dict]:
    """List confirmed bookings starting on a date (YYYY-MM-DD, restaurant local time)."""
    return await run_for_tenant(ctx, bookings.list_bookings, date)


@mcp.tool()
async def create_booking(
    table_id: int, guest_name: str, party_size: int, starts_at: str, ctx: Context
) -> dict[str, Any]:
    """Book a table for 2 hours. starts_at is ISO 8601 with a UTC offset."""
    return await run_for_tenant(
        ctx, bookings.create_booking, table_id, guest_name, party_size, starts_at
    )


@mcp.tool()
async def cancel_booking(booking_id: str, ctx: Context) -> dict[str, Any]:
    """Cancel a booking by its id."""
    return await run_for_tenant(ctx, bookings.cancel_booking, booking_id)


if __name__ == "__main__":
    mcp.run(
        "streamable-http",
        host="127.0.0.1",
        port=int(os.environ.get("TABLETAP_PORT", "8000")),
        stateless_http=True,
    )
