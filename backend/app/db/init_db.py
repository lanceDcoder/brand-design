"""Database initialization and migration setup."""
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import inspect, text

from app.core.config import settings
from app.models.models import Base


def ensure_strategy_key_column(connection):
    """Add the strategy selector to existing installs, defaulting to grid."""
    inspector = inspect(connection)
    schema = "deriv_grid_bot"
    if "grid_configurations" not in inspector.get_table_names(schema=schema):
        return
    columns = {
        column["name"]
        for column in inspector.get_columns("grid_configurations", schema=schema)
    }
    if "strategy_key" not in columns:
        connection.execute(text(
            "ALTER TABLE deriv_grid_bot.grid_configurations "
            "ADD COLUMN strategy_key VARCHAR(32) NOT NULL DEFAULT 'legacy_grid'"
        ))


async def init_db():
    """Create all tables."""
    engine = create_async_engine(settings.DATABASE_URL, echo=True)
    async with engine.begin() as conn:
        await conn.execute(text("CREATE SCHEMA IF NOT EXISTS deriv_grid_bot"))
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(ensure_strategy_key_column)
        # Existing databases may have been initialized with String(4), which
        # truncates neither ABOVE nor BELOW and causes every order insert to fail.
        await conn.execute(text(
            "ALTER TABLE deriv_grid_bot.orders "
            "ALTER COLUMN grid_direction TYPE VARCHAR(5)"
        ))
    await engine.dispose()
    print("Database tables created successfully")


if __name__ == "__main__":
    asyncio.run(init_db())
