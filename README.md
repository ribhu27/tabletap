# TableTap

A small MCP server for restaurant table bookings. Each restaurant gets its own PostgreSQL schema and its own role, so one restaurant can never read another's bookings, even if the app code has a bug.

I had 8 hours for this, so I spent them on the two things that matter most: **tenant isolation** and **no double bookings**. Both are enforced by the database rather than by app code, and both have tests. Design notes are in [DECISIONS.md](DECISIONS.md).

## What it does

Three tools:

| Tool | What it does |
|---|---|
| `list_bookings(date)` | Confirmed bookings for that day (restaurant's local date) |
| `create_booking(table_id, guest_name, party_size, starts_at)` | Books a table for 2 hours |
| `cancel_booking(booking_id)` | Marks a booking cancelled |

The restaurant comes from the bearer token, never from a tool argument, so you can't ask for someone else's data.

## Run it

Needs Python 3.11+ and PostgreSQL 16+. The commands below are for PowerShell.

```powershell
# 1. Install
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Create the database
createdb -U postgres -h localhost tabletap

# 3. Connection strings (pick your own app password)
$env:TABLETAP_ADMIN_URL    = "postgresql://postgres:ADMIN_PASSWORD@localhost:5432/tabletap"
$env:TABLETAP_DATABASE_URL = "postgresql://tabletap_app:APP_PASSWORD@localhost:5432/tabletap"

# 4. One-time setup
python -m tabletap.admin setup

# 5. Add two demo restaurants
python -m tabletap.admin add spice --name "Spice Route" --timezone Asia/Kolkata  --tables 2,4,6 --token demo-token-spice
python -m tabletap.admin add olive --name "Olive House" --timezone Europe/London --tables 2,2,4 --token demo-token-olive

# 6. Start the server  ->  http://127.0.0.1:8000/mcp
python -m tabletap.server
```

Send `Authorization: Bearer demo-token-spice` with every request.

- The admin URL must be a superuser. It's only used for setup and admin commands.
- `--tables 2,4,6` means three tables with 2, 4 and 6 seats, numbered 1, 2 and 3.

## Tests

```powershell
pytest -v
```

The tests cover isolation between restaurants, concurrent double-booking attempts, and onboarding. They drop and recreate a database called `tabletap_test`.

## Adding or removing a restaurant

No restart needed, because tokens are checked on every request.

```powershell
python -m tabletap.admin add SLUG --name NAME --timezone ZONE --tables 2,4   # prints a new token
python -m tabletap.admin remove SLUG                                         # disables the token, keeps the data
```

## How it works

- **Registry:** `public.tenants` holds each restaurant's slug, timezone, schema, role and a SHA-256 hash of its token. Plain tokens are never stored.
- **Per restaurant:** a schema `r_<slug>` with `restaurant_tables` and `bookings`, plus a role that can only touch that schema.
- **Per request:** the token is hashed and looked up, then `SET ROLE` and `search_path` are set for that transaction only, so a pooled connection can't carry one restaurant into the next request.
- **Double booking:** an exclusion constraint on `(table_id, time range)` for confirmed bookings. It holds under concurrent requests because Postgres does the check, not Python.
- **Onboarding** runs in a single transaction, so a restaurant is either fully created or not created at all.

## Rules

- `starts_at` needs a UTC offset (e.g. `2026-12-01T19:00:00+05:30`), must be in the future, and must be within the next year.
- The party size must fit the table.
- Cancelling keeps the row. Cancelling twice is harmless.

## What I left out (8-hour scope)

- **No opening hours.** You can book at 3am.
- **Fixed bookings:** every booking is 2 hours, and tables can't be edited after onboarding.
- **No TLS, rate limiting or token rotation.** Run it locally only.
- **A removed restaurant can't be re-added** under the same slug.
- **Roles are a safety net, not an injection defence.** Injected SQL could `SET ROLE`, which is why every query uses bound parameters.

With more time, I'd add opening hours, token rotation and an audit log, in that order.
