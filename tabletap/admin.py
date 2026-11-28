"""Database setup and restaurant management.

    python -m tabletap.admin setup
    python -m tabletap.admin add SLUG --name NAME --timezone ZONE --tables 2,4,4
    python -m tabletap.admin remove SLUG
"""

import argparse
import asyncio
import os
import re
import secrets
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

import asyncpg

from tabletap.db import hash_token

SQL_DIR = Path(__file__).parent / "sql"

SLUG_PATTERN = re.compile(r"[a-z][a-z0-9_]{0,29}")


async def setup(conn: asyncpg.Connection, app_password: str) -> None:
    """Create the server's login role and the shared registry."""
    exists = await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname = 'tabletap_app'")
    async with conn.transaction():
        if not exists:
            statement = await conn.fetchval(
                "SELECT format('CREATE ROLE tabletap_app LOGIN NOINHERIT PASSWORD %L', $1::text)",
                app_password,
            )
            await conn.execute(statement)
        await conn.execute((SQL_DIR / "registry.sql").read_text())


async def add_restaurant(
    conn: asyncpg.Connection,
    slug: str,
    name: str,
    timezone: str,
    capacities: list[int],
    token: str | None = None,
) -> str:
    """Create everything for a new restaurant and return its token."""
    if not SLUG_PATTERN.fullmatch(slug):
        raise ValueError("slug: lowercase letters, digits and _, starting with a letter, max 30")
    ZoneInfo(timezone)
    if not capacities:
        raise ValueError("at least one table is needed")
    token = token or secrets.token_urlsafe(32)

    database = await conn.fetchval("SELECT current_database()")
    schema = f"r_{slug}"
    role = f"{database}__{slug}"
    if not re.fullmatch(r"[a-z0-9_]{1,63}", role):
        raise ValueError("database name and slug do not make a valid role name")

    async with conn.transaction():
        await conn.execute(f'CREATE ROLE "{role}" NOLOGIN')
        await conn.execute(f'CREATE SCHEMA "{schema}"')
        await conn.execute("SELECT set_config('search_path', $1, true)", schema)
        await conn.execute((SQL_DIR / "tenant.sql").read_text())
        await conn.executemany(
            "INSERT INTO restaurant_tables (id, capacity) VALUES ($1, $2)",
            list(enumerate(capacities, start=1)),
        )

        await conn.execute(f'GRANT USAGE ON SCHEMA "{schema}" TO "{role}"')
        await conn.execute(f'GRANT SELECT ON restaurant_tables TO "{role}"')
        await conn.execute(f'GRANT SELECT, INSERT, UPDATE ON bookings TO "{role}"')
        await conn.execute(f'GRANT "{role}" TO tabletap_app WITH INHERIT FALSE, SET TRUE')

        await conn.execute(
            """
            INSERT INTO public.tenants
                (slug, name, timezone, schema_name, role_name, token_hash)
            VALUES ($1, $2, $3, $4, $5, $6)
            """,
            slug, name, timezone, schema, role, hash_token(token),
        )
    return token


async def remove_restaurant(conn: asyncpg.Connection, slug: str) -> None:
    """Stop the token working. The data is kept."""
    result = await conn.execute(
        "UPDATE public.tenants SET active = false, left_at = now() WHERE slug = $1 AND active",
        slug,
    )
    if result == "UPDATE 0":
        raise ValueError(f"no active restaurant called {slug!r}")


async def main() -> None:
    parser = argparse.ArgumentParser(prog="tabletap.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup")
    add = commands.add_parser("add")
    add.add_argument("slug")
    add.add_argument("--name", required=True)
    add.add_argument("--timezone", required=True)
    add.add_argument("--tables", required=True, help="seats per table, e.g. 2,4,6")
    add.add_argument("--token", help="a random one is created if left out")
    commands.add_parser("remove").add_argument("slug")
    args = parser.parse_args()

    conn = await asyncpg.connect(os.environ["TABLETAP_ADMIN_URL"])
    try:
        if args.command == "setup":
            password = urlsplit(os.environ["TABLETAP_DATABASE_URL"]).password
            if not password:
                raise ValueError("TABLETAP_DATABASE_URL needs a password")
            await setup(conn, unquote(password))
            print("Database is ready.")
        elif args.command == "add":
            capacities = [int(seats) for seats in args.tables.split(",")]
            token = await add_restaurant(
                conn, args.slug, args.name, args.timezone, capacities, args.token
            )
            print(f"Added {args.slug}. Token (only shown now): {token}")
        else:
            await remove_restaurant(conn, args.slug)
            print(f"Removed {args.slug}. Its token no longer works; data is kept.")
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
