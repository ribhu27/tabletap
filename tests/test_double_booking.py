"""Requirement 4: no double booking, even for simultaneous requests."""

import asyncio
from datetime import timedelta

import asyncpg
import pytest

from tabletap import bookings
from tabletap.db import find_tenant
from tests.conftest import SPICE_TOKEN, booking_args, call_tool, future_time, text_of


async def test_only_one_simultaneous_request_wins(urls):
    async with asyncpg.create_pool(urls["app"], min_size=10, max_size=10) as pool:
        spice = await find_tenant(pool, SPICE_TOKEN)

        for round_number in range(5):
            base = future_time(10) + timedelta(days=round_number)
            starts = [base + timedelta(minutes=5 * i) for i in range(20)]

            results = await asyncio.gather(
                *(
                    bookings.create_booking(pool, spice, 1, f"Guest {i}", 2, s.isoformat())
                    for i, s in enumerate(starts)
                ),
                return_exceptions=True,
            )

            winners = [r for r in results if isinstance(r, dict)]
            losers = [r for r in results if not isinstance(r, dict)]
            assert len(winners) == 1
            assert all(isinstance(r, bookings.BookingError) for r in losers), losers
            assert all("already booked" in str(r) for r in losers)

            day = base.date().isoformat()
            assert len(await bookings.list_bookings(pool, spice, day)) == 1


async def test_simultaneous_requests_through_the_server(server_url):
    arguments = booking_args(future_time(12))
    results = await asyncio.gather(
        *(call_tool(server_url, SPICE_TOKEN, "create_booking", arguments) for _ in range(10))
    )
    assert sum(not r.is_error for r in results) == 1
    assert all("already booked" in text_of(r) for r in results if r.is_error)


async def test_overlap_boundaries_other_tables_and_cancellation(urls):
    async with asyncpg.create_pool(urls["app"]) as pool:
        spice = await find_tenant(pool, SPICE_TOKEN)
        start = future_time(12)

        async def book(table_id, when):
            return await bookings.create_booking(
                pool, spice, table_id, "Asha", 2, when.isoformat()
            )

        first = await book(1, start)

        for offset in (timedelta(minutes=119), timedelta(minutes=-119)):
            with pytest.raises(bookings.BookingError, match="already booked"):
                await book(1, start + offset)

        await book(1, start + timedelta(hours=2))
        await book(1, start - timedelta(hours=2))
        await book(2, start)

        await bookings.cancel_booking(pool, spice, first["booking_id"])
        await bookings.cancel_booking(pool, spice, first["booking_id"])
        await book(1, start)
