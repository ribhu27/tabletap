
CREATE TABLE restaurant_tables (
    id       integer PRIMARY KEY,
    capacity integer NOT NULL CHECK (capacity > 0)
);

CREATE TABLE bookings (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    table_id   integer NOT NULL REFERENCES restaurant_tables (id),
    guest_name text NOT NULL,
    party_size integer NOT NULL CHECK (party_size > 0),
    starts_at  timestamptz NOT NULL,
    ends_at    timestamptz NOT NULL CHECK (ends_at = starts_at + interval '2 hours'),
    status     text NOT NULL DEFAULT 'confirmed'
               CHECK (status IN ('confirmed', 'cancelled')),

    CONSTRAINT no_double_booking EXCLUDE USING gist (
        table_id WITH =,
        tstzrange(starts_at, ends_at) WITH &&
    ) WHERE (status = 'confirmed')
);
