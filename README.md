# TableTap

A booking server for restaurants. Each restaurant's data is kept separate in the database, and the same table can't be booked twice at the same time.

Design notes: [DECISIONS.md](DECISIONS.md)

## Tools

- `list_bookings(date)`: see bookings for a day
- `create_booking(table_id, guest_name, party_size, starts_at)`: book a table for 2 hours
- `cancel_booking(booking_id)`: cancel a booking

## How to run

We will need Python 3.11+ and PostgreSQL 16+.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

createdb -U postgres -h localhost tabletap

$env:TABLETAP_ADMIN_URL    = "postgresql://postgres:ADMIN_PASSWORD@localhost:5432/tabletap"
$env:TABLETAP_DATABASE_URL = "postgresql://tabletap_app:APP_PASSWORD@localhost:5432/tabletap"

python -m tabletap.admin setup
python -m tabletap.admin add spice --name "Spice Route" --timezone Asia/Kolkata --tables 2,4,6 --token demo-token-spice
python -m tabletap.admin add olive --name "Olive House" --timezone Europe/London --tables 2,2,4 --token demo-token-olive
python -m tabletap.server
```

The server runs at `http://127.0.0.1:8000/mcp`. Send `Authorization: Bearer demo-token-spice` (or `demo-token-olive`) with each request.

## Tests

```powershell
pytest -v
```

## Add or remove a restaurant

```powershell
python -m tabletap.admin add SLUG --name NAME --timezone ZONE --tables 2,4
python -m tabletap.admin remove SLUG
```

No restart needed.

## How tenants are stored

- `public.tenants` is the list of restaurants: name, timezone, schema, role and a hash of the token. Plain tokens are never stored.
- Each restaurant has its own schema, `r_<slug>`, with two tables: `restaurant_tables` and `bookings`.
- Each restaurant has its own database role that can only access its own schema.
- A removed restaurant's token stops working, but its data is kept.

## How the server picks the schema

1. Read the token from the `Authorization` header. The restaurant is never a tool argument.
2. Hash the token and look it up in `public.tenants`.
3. Start a transaction and switch to that restaurant's role and schema. The switch lasts only for that transaction, so a reused connection never keeps the previous restaurant.
4. Run the query. If it tries to touch another schema, PostgreSQL refuses it.

Double booking is blocked by a database rule that stops two confirmed bookings on the same table from overlapping, so it holds even when requests arrive at the same moment.

## Not done (out of time)

- Opening hours
- Changing tables after setup
- TLS and rate limiting (local use only)
