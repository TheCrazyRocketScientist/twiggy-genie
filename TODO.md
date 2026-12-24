# TODO

- [ ] **Alembic migrations (around day 3, once the schema is stable).** Until then the schema is created with `SQLModel.metadata.create_all()` and the DB is reset and reseeded on schema changes. Then: add Alembic, generate one baseline migration of the final schema, review it by hand (autogenerate misses some constraint and index changes), stamp the Neon DB, switch startup from `create_all()` to `alembic upgrade head`, and document it in ARCHITECTURE.md.
