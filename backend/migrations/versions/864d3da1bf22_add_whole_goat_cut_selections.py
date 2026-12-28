"""Add whole goat cut selections

Revision ID: 864d3da1bf22
Revises: 7e6f8b724a35
Create Date: 2026-12-27 23:22:10.625189

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision = '864d3da1bf22'
down_revision = '7e6f8b724a35'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('cart_items', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cut_selections', sa.Text(), nullable=True))

    with op.batch_alter_table('order_items', schema=None) as batch_op:
        batch_op.add_column(sa.Column('cut_selections', sa.Text(), nullable=True))

    with op.batch_alter_table('products', schema=None) as batch_op:
        batch_op.add_column(sa.Column('is_whole_goat', sa.Boolean(), server_default=sa.text('false'), nullable=False))


def downgrade():
    with op.batch_alter_table('products', schema=None) as batch_op:
        batch_op.drop_column('is_whole_goat')

    with op.batch_alter_table('order_items', schema=None) as batch_op:
        batch_op.drop_column('cut_selections')

    with op.batch_alter_table('cart_items', schema=None) as batch_op:
        batch_op.drop_column('cut_selections')
