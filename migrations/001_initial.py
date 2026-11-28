"""Initial schema for LeadHunter"""
revision = '001'
down_revision = None
branch_labels = ('leadhunter',)

from alembic import op
import sqlalchemy as sa


def upgrade():
    op.create_table('users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('telegram_id', sa.String(length=32), nullable=False),
        sa.Column('language', sa.String(length=8), server_default='ru', nullable=True),
        sa.Column('status', sa.String(length=16), server_default='active', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('telegram_id')
    )
    op.create_index('ix_users_telegram_id', 'users', ['telegram_id'], unique=False)

    op.create_table('sales_profiles',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('services', sa.JSON(), server_default='{}', nullable=True),
        sa.Column('target_industries', sa.JSON(), server_default='{}', nullable=True),
        sa.Column('target_regions', sa.JSON(), server_default='{}', nullable=True),
        sa.Column('target_client_types', sa.JSON(), server_default='{}', nullable=True),
        sa.Column('minimum_budget', sa.String(length=64), nullable=True),
        sa.Column('excluded_terms', sa.JSON(), server_default='{}', nullable=True),
        sa.Column('preferred_sources', sa.JSON(), server_default='{}', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )

    op.create_table('leads',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('lead_id', sa.String(length=32), nullable=False),
        sa.Column('normalized_name', sa.String(length=512), nullable=False),
        sa.Column('company_domain', sa.String(length=255), nullable=True),
        sa.Column('lead_type', sa.String(length=32), nullable=False),
        sa.Column('country', sa.String(length=64), nullable=True),
        sa.Column('city', sa.String(length=128), nullable=True),
        sa.Column('industry', sa.String(length=128), nullable=True),
        sa.Column('status', sa.String(length=32), server_default='new', nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('lead_id')
    )
    op.create_index('ix_leads_normalized_name', 'leads', ['normalized_name'], unique=False)


def downgrade():
    op.drop_index('ix_leads_normalized_name', table_name='leads')
    op.drop_table('leads')
    op.drop_table('sales_profiles')
    op.drop_index('ix_users_telegram_id', table_name='users')
    op.drop_table('users')
