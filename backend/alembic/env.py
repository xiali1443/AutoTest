from alembic import context
from sqlalchemy import create_engine
from app.models.entities import Base
from app.core.config import Settings

target_metadata=Base.metadata
url=Settings.from_env().database_url
if context.is_offline_mode():
    context.configure(url=url,target_metadata=target_metadata,literal_binds=True,dialect_opts={"paramstyle":"named"})
    with context.begin_transaction(): context.run_migrations()
else:
    with create_engine(url).connect() as connection:
        context.configure(connection=connection,target_metadata=target_metadata,compare_type=True)
        with context.begin_transaction(): context.run_migrations()
