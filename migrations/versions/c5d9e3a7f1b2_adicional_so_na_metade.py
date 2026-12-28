"""adicional so na metade da pizza

Revision ID: c5d9e3a7f1b2
Revises: b3e7f1a9c2d4
Create Date: 2026-12-27 10:00:00

"""
from alembic import op
import sqlalchemy as sa


revision = 'c5d9e3a7f1b2'
down_revision = 'b3e7f1a9c2d4'
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table('addons') as b:
        b.add_column(sa.Column('price_whole_side', sa.Numeric(8, 2), nullable=True))
        b.add_column(sa.Column('price_half_side', sa.Numeric(8, 2), nullable=True))


def downgrade():
    with op.batch_alter_table('addons') as b:
        b.drop_column('price_half_side')
        b.drop_column('price_whole_side')
