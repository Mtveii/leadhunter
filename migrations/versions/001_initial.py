"""Initial schema for LeadHunter (all tables from the ORM metadata)."""

from alembic import op

from app.database import models  # noqa: F401
from app.database.session import Base

revision = "001"
down_revision = None
branch_labels = ("leadhunter",)


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
