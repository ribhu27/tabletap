"""The three booking operations."""

import uuid
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import asyncpg

from tabletap.db import Tenant, tenant_transaction

BOOKING_LENGTH = timedelta(hours=2)
MAX_DAYS_AHEAD = 365
MAX_NAME_LENGTH = 100
INSERT_ATTEMPTS = 5


class BookingError(Exception):
    """A problem the caller can understand and fix."""


def _to_dict(row: asyncpg.Record, zone: ZoneInfo) -> dict:
    return {
        "booking_id": str(row["id"]),
        "table_id": row["table_id"],
        "guest_name": row["guest_name"],
        "party_size": row["party_size"],
        "starts_at": row["starts_at"].astimezone(zone).isoformat(),
        "ends_at": row["ends_at"].astimezone(zone).isoformat(),
        "status": row["status"],
    }


def _parse_start(value: str) -> datetime:
    try:
        starts_at = datetime.fromisoformat(value)
    except ValueError:
        raise BookingError("starts_at must be an ISO 8601 date and time") from None
    if starts_at.tzinfo is None:
        raise BookingError("starts_at must include a UTC offset, such as +05:30")

    now = datetime.now(timezone.utc)
    if starts_at <= now:
        raise BookingError("starts_at must be in the future")
    if starts_at > now + timedelta(days=MAX_DAYS_AHEAD):
        raise BookingError(f"starts_at must be within {MAX_DAYS_AHEAD} days")
    return starts_at


async def list_bookings(pool: asyncpg.Pool, tenant: Tenant, day: str) -> list[dict]:
    """Confirmed bookings that start on this date in the restaurant's timezone."""
    try:
        wanted = date.fromisoformat(day)
    except ValueError:
        raise BookingError("date must look like YYYY-MM-DD") from None

    async with tenant_transaction(pool, tenant) as conn:
        rows = await conn.fetch(
            """
            SELECT * FROM bookings
            WHERE status = 'confirmed'
              AND starts_at >= $1::date::timestamp AT TIME ZONE $2
              AND starts_at < ($1::date + 1)::timestamp AT TIME ZONE $2
            ORDER BY starts_at, table_id
            """,
            wanted,
            tenant.timezone,
        )

    zone = ZoneInfo(tenant.timezone)
    return [_to_dict(row, zone) for row in rows]


async def create_booking(
    pool: asyncpg.Pool,
    tenant: Tenant,
    table_id: int,
    guest_name: str,
    party_size: int,
    starts_at: str,
) -> dict:
    guest_name = guest_name.strip()
    if not guest_name or len(guest_name) > MAX_NAME_LENGTH or "\x00" in guest_name:
        raise BookingError(f"guest_name must be 1 to {MAX_NAME_LENGTH} characters")
    if party_size < 1:
        raise BookingError("party_size must be at least 1")
    start = _parse_start(starts_at)

    for attempt in range(1, INSERT_ATTEMPTS + 1):
        try:
            async with tenant_transaction(pool, tenant) as conn:
                capacity = await conn.fetchval(
                    "SELECT capacity FROM restaurant_tables WHERE id = $1::bigint",
                    table_id,
                )
                if capacity is None:
                    raise BookingError("table not found")
                if party_size > capacity:
                    raise BookingError(f"this table seats at most {capacity}")

                row = await conn.fetchrow(
                    """
                    INSERT INTO bookings
                        (table_id, guest_name, party_size, starts_at, ends_at)
                    VALUES ($1, $2, $3, $4, $5)
                    RETURNING *
                    """,
                    table_id,
                    guest_name,
                    party_size,
                    start,
                    start + BOOKING_LENGTH,
                )
            return _to_dict(row, ZoneInfo(tenant.timezone))
        except asyncpg.ExclusionViolationError:
            raise BookingError("this table is already booked at that time") from None
        except asyncpg.DeadlockDetectedError:
            if attempt == INSERT_ATTEMPTS:
                raise


async def cancel_booking(pool: asyncpg.Pool, tenant: Tenant, booking_id: str) -> dict:
    """Mark a booking as cancelled. Cancelling it again changes nothing."""
    try:
        key = uuid.UUID(booking_id)
    except ValueError:
        raise BookingError("booking not found") from None

    async with tenant_transaction(pool, tenant) as conn:
        row = await conn.fetchrow(
            "UPDATE bookings SET status = 'cancelled' WHERE id = $1 RETURNING *",
            key,
        )
    if row is None:
        raise BookingError("booking not found")
    return _to_dict(row, ZoneInfo(tenant.timezone))
