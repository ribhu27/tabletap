"""Finding the caller's restaurant and running queries inside it."""

import hashlib
from contextlib import asynccontextmanager
from dataclasses import dataclass

import asyncpg


@dataclass(frozen=True)
class Tenant:
    slug: str
    timezone: str
    schema_name: str
    role_name: str


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def find_tenant(pool: asyncpg.Pool, token: str) -> Tenant | None:
    row = await pool.fetchrow(
        """
        SELECT slug, timezone, schema_name, role_name
        FROM public.tenants
        WHERE token_hash = $1 AND active
        """,
        hash_token(token),
    )
    return Tenant(**row) if row else None


@asynccontextmanager
async def tenant_transaction(pool: asyncpg.Pool, tenant: Tenant):
    """Yield a connection that is limited to one restaurant.

    The third argument of set_config makes each setting last only until the
    transaction ends, so nothing carries over to the next user of the
    pooled connection.
    """
    async with pool.acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "SELECT set_config('role', $1, true), set_config('search_path', $2, true)",
                tenant.role_name,
                tenant.schema_name,
            )
            yield conn
