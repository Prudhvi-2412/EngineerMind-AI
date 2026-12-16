"""Initial schema for a new EngineeringMind database.

Revision ID: 0001_initial
"""
from alembic import op
from app.infrastructure.persistence.postgres.models.base import Base
from app.infrastructure.persistence.postgres.models import organization_model, user_model, refresh_token_model, github_models, engineering_event_model

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    # Bootstrap the full SQLAlchemy metadata. Subsequent revisions must be
    # explicit alter/create operations so deployed databases upgrade safely.
    Base.metadata.create_all(bind=op.get_bind())

def downgrade():
    raise RuntimeError("The initial schema migration is intentionally irreversible; use a database backup to recover.")
