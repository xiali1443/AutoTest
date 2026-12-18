from alembic import context
from sqlalchemy import create_engine
from app.models.entities import Base
from app.core.config import Settings
target_metadata=Base.metadata

def run_connection(connection):
    context.configure(connection=connection,target_metadata=target_metadata,compare_type=True)
    with context.begin_transaction(): context.run_migrations()

if context.is_offline_mode():
    context.configure(url=Settings.from_env().database_url,target_metadata=target_metadata,literal_binds=True,dialect_opts={"paramstyle":"named"})
    with context.begin_transaction(): context.run_migrations()
else:
    supplied=context.config.attributes.get("connection")
    if supplied is not None:
        run_connection(supplied)
    else:
        with create_engine(Settings.from_env().database_url).connect() as connection: run_connection(connection)
