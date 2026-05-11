# Migration policy

> See PRODUCTION_AUDIT.md DB-13.

## Rules

1. **`CREATE INDEX` on large tables must use `CONCURRENTLY`.**
   Default `CREATE INDEX` takes an `ACCESS EXCLUSIVE` lock that blocks writes
   for the duration of the build — unacceptable on `runs`, `agent_memories`,
   `audit_logs`, `chat_messages`, or any other million-row table in prod.

   ```python
   from alembic import op

   def upgrade() -> None:
       # CONCURRENTLY cannot run inside a transaction; open an autocommit block
       with op.get_context().autocommit_block():
           op.create_index(
               "idx_runs_user_created", "runs", ["user_id", "created_at"],
               postgresql_concurrently=True,
               if_not_exists=True,
           )
   ```

2. **`DROP INDEX` is fine without CONCURRENTLY** — it's metadata-only.

3. **Adding NULL columns** is safe (instant). **Adding NOT NULL columns**
   on a big table requires a multi-step migration:
   - First migration: add NULLABLE column + backfill in batches
   - Second migration: switch to NOT NULL + drop default

4. **Renaming/dropping columns** must be done as a 3-step deploy:
   - Step 1: app stops reading the column (still writes)
   - Step 2: app stops writing the column
   - Step 3: migration drops it

5. **No application code should run inside a migration**. Migrations
   `p1l2t3w4h5s6_encrypt_platform_webhook_secrets.py` is an exception
   (encrypts existing rows in place) and is justified there because the
   encryption helper is pure and deterministic.

## Empty tables exemption

For tables introduced by the same migration, plain `CREATE INDEX` is fine —
the table has no rows yet, so no lock duration risk. The example
`c1h2a3t4m5s6_create_chat_sessions_and_messages.py` does this correctly.

## Checklist when adding a migration

- [ ] Will this lock writes on a production-size table for > 100ms?
  If yes → use `postgresql_concurrently=True` inside `autocommit_block()`.
- [ ] Will the application be broken between migrate-step and code-deploy?
  If yes → split into multiple migrations + multiple deploys.
- [ ] Is there a downgrade path? If irreversible (e.g. encrypted data),
  document it in the migration's docstring.
- [ ] If the migration reads or writes data, is the operation idempotent so
  a retry / partial failure won't corrupt anything?
