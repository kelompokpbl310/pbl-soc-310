"""Add is_featured to reviews

Revision ID: 7e6f8b724a35
Revises: b4f19c72e0d3
Create Date: 2026-12-27 23:10:38.146262

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision = '7e6f8b724a35'
down_revision = 'b4f19c72e0d3'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('reviews', schema=None) as batch_op:
        batch_op.add_column(sa.Column('is_featured', sa.Boolean(), server_default=sa.text('false'), nullable=False))


def downgrade():
    with op.batch_alter_table('reviews', schema=None) as batch_op:
        batch_op.drop_column('is_featured')
