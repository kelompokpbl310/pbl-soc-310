"""Remove menu_types table and products.menu_type_id

The storefront now uses categories (kategori) exclusively, so the menu type
feature is removed end to end: model, routes, templates and schema.

Revision ID: e7d4a2c9f1b6
Revises: df243c86e51a
Create Date: 2026-12-17

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e7d4a2c9f1b6'
down_revision = 'df243c86e51a'
branch_labels = None
depends_on = None


def upgrade():
    # MySQL auto-names unnamed foreign keys (products_ibfk_N), so look the
    # real constraint name up instead of hardcoding it.
    conn = op.get_bind()
    row = conn.execute(sa.text(
        "SELECT CONSTRAINT_NAME FROM information_schema.KEY_COLUMN_USAGE "
        "WHERE TABLE_SCHEMA = DATABASE() "
        "AND TABLE_NAME = 'products' "
        "AND COLUMN_NAME = 'menu_type_id' "
        "AND REFERENCED_TABLE_NAME = 'menu_types'"
    )).first()
    if row:
        op.drop_constraint(row[0], 'products', type_='foreignkey')
    op.drop_column('products', 'menu_type_id')
    op.drop_table('menu_types')


def downgrade():
    op.create_table(
        'menu_types',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=50), nullable=False),
        sa.Column('slug', sa.String(length=50), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('icon', sa.String(length=255), nullable=True),
        sa.Column('display_order', sa.Integer(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('name'),
        sa.UniqueConstraint('slug'),
    )
    op.add_column('products', sa.Column('menu_type_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'products_menu_type_id_fkey', 'products', 'menu_types',
        ['menu_type_id'], ['id'],
    )
