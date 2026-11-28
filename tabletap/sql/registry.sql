
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;

CREATE TABLE IF NOT EXISTS public.tenants (
    slug        text PRIMARY KEY,
    name        text NOT NULL,
    timezone    text NOT NULL,
    schema_name text NOT NULL UNIQUE,
    role_name   text NOT NULL UNIQUE,
    token_hash  text NOT NULL UNIQUE,
    active      boolean NOT NULL DEFAULT true,
    left_at     timestamptz
);

REVOKE ALL ON public.tenants FROM PUBLIC;
GRANT SELECT ON public.tenants TO tabletap_app;
