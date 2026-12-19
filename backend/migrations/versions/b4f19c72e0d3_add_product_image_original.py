"""Add products.image_original for archived raw uploads

The displayed image is a compressed WebP stored under static/. The admin's
original file is kept untouched outside static/ in uploads/products/ and only
its filename is recorded here.

Revision ID: b4f19c72e0d3
Revises: e7d4a2c9f1b6
Create Date: 2026-12-19

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'b4f19c72e0d3'
down_revision = 'e7d4a2c9f1b6'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('products', sa.Column('image_original', sa.String(length=255), nullable=True))


def downgrade():
    op.drop_column('products', 'image_original')
