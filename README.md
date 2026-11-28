# TableTap

A booking server for restaurants. Each restaurant's data is kept separate in the database, and the same table can't be booked twice at the same time.

I had 8 hours, so I focused on those two things. My reasoning is in [DECISIONS.md](DECISIONS.md).

## Tools

- `list_bookings(date)`: see bookings for a day
- `create_booking(table_id, guest_name, party_size, starts_at)`: book a table for 2 hours
- `cancel_booking(booking_id)`: cancel a booking

## How to run

You need Python 3.11+ and PostgreSQL 16+.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

createdb -U postgres -h localhost tabletap

$env:TABLETAP_ADMIN_URL    = "postgresql://postgres:ADMIN_PASSWORD@localhost:5432/tabletap"
$env:TABLETAP_DATABASE_URL = "postgresql://tabletap_app:APP_PASSWORD@localhost:5432/tabletap"

python -m tabletap.admin setup
python -m tabletap.admin add spice --name "Spice Route" --timezone Asia/Kolkata --tables 2,4,6 --token demo-token-spice
python -m tabletap.server
```

The server runs at `http://127.0.0.1:8000/mcp`. Send `Authorization: Bearer demo-token-spice` with each request.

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

## How it works

- Each restaurant gets its own schema and database role. It can't see other restaurants' data.
- The restaurant is identified by its token, never by a tool argument.
- PostgreSQL itself blocks overlapping bookings, so double booking is impossible even with simultaneous requests.

## Not done (out of time)

- Opening hours
- Changing tables after setup
- TLS and rate limiting (local use only)
