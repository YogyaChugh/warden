from alembic import context
from sqlalchemy import create_engine, text

from app.config import settings
from app.db.models import Base

# LangGraph creates and owns its checkpoint tables; leave them out of our migrations.
def include_name(name, type_, parent_names):
    return not (type_ == "table" and name.startswith("checkpoint"))

engine = create_engine(settings().database_url)
with engine.connect() as conn:
    conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    conn.commit()
    context.configure(connection=conn, target_metadata=Base.metadata, include_name=include_name)
    with context.begin_transaction():
        context.run_migrations()
