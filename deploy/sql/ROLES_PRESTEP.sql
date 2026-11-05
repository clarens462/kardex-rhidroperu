-- PROPOSED ONLY. Executed by an authorized superuser operator BEFORE revision a7b3c9d1e2f4. PostgreSQL >= 16.
-- No role may be superuser, BYPASSRLS, CREATEROLE, CREATEDB or REPLICATION. Nobody becomes a member of the owner.
CREATE ROLE kardex_gre_owner NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE kardex_gre_backend NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE kardex_gre_worker NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
-- Backend login inherits the GRE backend grants but cannot SET ROLE to the group (and never to the owner).
GRANT kardex_gre_backend TO kardex_app WITH INHERIT TRUE, SET FALSE;
