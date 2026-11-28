# TableTap

MCP server for restaurant table bookings. One PostgreSQL schema per restaurant (tenant), so data is isolated at the database level, not just in app code.

Tools:
- `list_bookings(date)`
- `create_booking(table_id, guest_name, party_size, starts_at)`
- `cancel_booking(booking_id)`

Bookings are 2 hours long.

## Requirements

- Python 3.11+ (tested on 3.15)
- PostgreSQL 16+ (tested on 19), with `createdb` on the PATH or called by full path
- Windows PowerShell for the commands below

## Step by step

**1. Go to the project folder and create a virtualenv**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**2. Create the database**

```powershell
# create the DB once
& "C:\Program Files\PostgreSQL\19\bin\createdb.exe" -U postgres -h localhost tabletap
```

**3. Set the two connection strings**

```powershell
$env:TABLETAP_ADMIN_URL = "postgresql://postgres:ADMIN_PASSWORD@localhost:5432/tabletap"
$env:TABLETAP_DATABASE_URL = "postgresql://tabletap_app:APP_PASSWORD@localhost:5432/tabletap"
```

- `TABLETAP_ADMIN_URL` must use a superuser (e.g. `postgres`). It is used for setup and admin commands only.
- `TABLETAP_DATABASE_URL` is what the server runs as. Pick your own app password (letters and numbers). It must have a password, or setup will refuse to run.

**4. Initialise the database**

```powershell
python -m tabletap.admin setup
```

This creates the `tabletap_app` login (only if it doesn't exist yet; an existing password is never changed) and the shared `public.tenants` registry. It also enables the `btree_gist` extension, which the double-booking constraint needs.

**5. Add the demo restaurants**

```powershell
python -m tabletap.admin add spice --name "Spice Route" --timezone Asia/Kolkata --tables 2,4,6 --token demo-token-spice
python -m tabletap.admin add olive --name "Olive House" --timezone Europe/London --tables 2,2,4 --token demo-token-olive
```

`--tables` is a comma-separated list of seats per table, so `2,4,6` means three tables seating 2, 4 and 6. Tables get IDs 1, 2, 3 in that order. Slugs must be lowercase letters, digits or `_`, start with a letter, and be at most 30 characters.

**6. Start the server**

```powershell
python -m tabletap.server
```

- Endpoint: `http://127.0.0.1:8000/mcp` (change the port with `TABLETAP_PORT`).
- Every request needs `Authorization: Bearer <token>`. The demo tokens are for local use only.

**7. Run the tests** (in the same terminal, with both variables set)

```powershell
pytest -v
```

The tests drop and recreate a database called `tabletap_test`. Don't point them at data you care about.

## Adding and removing restaurants while the server runs

No restart needed. Open a second terminal, set both environment variables, then:

```powershell
# add: leave out --token and a random one is generated and printed once
python -m tabletap.admin add SLUG --name NAME --timezone ZONE --tables 2,4

# remove: disables the token, keeps the data
python -m tabletap.admin remove SLUG
```

The server looks up the token on every request, so the change applies immediately.

## Storage

- `public.tenants`: the registry. Stores slug, name, timezone, schema name, role name, a SHA-256 hash of the token, an active flag and `left_at`. Plain tokens are never stored.
- Per tenant: schema `r_<slug>` with `restaurant_tables` and `bookings`.
- Per tenant: database role `<database>__<slug>`, granted only on its own schema. The server connects as `tabletap_app`, which can read the registry and `SET ROLE` into tenant roles but does not inherit their grants.
- Creating a tenant runs in one transaction, so it is either complete or not created at all.
- Double booking is blocked by an exclusion constraint on `(table_id, tstzrange(starts_at, ends_at))` for confirmed bookings. It holds under concurrent inserts, because the check happens in the database, not in app code.

## Schema resolution

1. The server reads the bearer token from the request header. The tenant is never a tool argument, so a caller cannot ask for another restaurant's data.
2. It hashes the token and looks it up among active tenants on each request.
3. It opens a transaction and sets `role` and `search_path` with `set_config(..., true)`. Both are transaction-local, so pooled connections don't carry one restaurant's settings into the next request.
4. Queries use unqualified table names and run inside the tenant's schema. Naming another schema is refused by PostgreSQL.

The roles protect against mistakes in our own queries. They are not a defence against SQL injection, since injected SQL could `SET ROLE`. All values are passed as bound parameters for that reason. There is no TLS and no rate limiting, so this is for local use only.

## Behaviour notes

- `starts_at` needs a UTC offset (e.g. `+05:30`), must be in the future, and must be within 365 days.
- `date` is the restaurant's local date. `list_bookings` returns the confirmed bookings starting that day.
- The party size must fit the table.
- Opening hours are not enforced.
- Cancelling sets `status` to `cancelled` and keeps the row. Cancelling twice does nothing harmful.
