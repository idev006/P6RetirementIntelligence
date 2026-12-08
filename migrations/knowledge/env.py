"""Alembic environment for the knowledge database. Migrations are written in plain SQL."""

from alembic import context
from sqlalchemy import create_engine, event

url = context.config.get_main_option("sqlalchemy.url")

if context.is_offline_mode():  # `--sql`: emit statements for review, e.g. before D1
    context.configure(url=url, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url)

    # Python's sqlite3 does not open a transaction before DDL, which would leave a failed
    # migration half applied. Take control of BEGIN so that a failure rolls back everything.
    @event.listens_for(engine, "connect")
    def _no_implicit_transactions(dbapi_connection, _record):
        dbapi_connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def _begin(connection):
        connection.exec_driver_sql("BEGIN IMMEDIATE")

    with engine.connect() as connection:
        context.configure(connection=connection, transactional_ddl=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
