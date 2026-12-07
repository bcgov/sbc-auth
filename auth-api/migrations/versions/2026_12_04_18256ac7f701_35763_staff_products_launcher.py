"""35763 - Staff dashboard permission updates

Revision ID: 18256ac7f701
Revises: c4e8f1a2b9d6
Create Date: 2026-12-04 00:00:00.000000

"""
from alembic import op


# revision identifiers, used by Alembic.
revision = '18256ac7f701'
down_revision = 'c4e8f1a2b9d6'
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""INSERT INTO permissions (membership_type_code, actions) VALUES ('STAFF', 'view_all_products_launcher');""")
    op.execute("""INSERT INTO permissions (membership_type_code, actions) VALUES ('MAXIMUS_STAFF', 'view_all_products_launcher');""")
    op.execute("""INSERT INTO permissions (membership_type_code, actions) VALUES ('CC_STAFF', 'view_all_products_launcher');""")


def downgrade():
    op.execute("delete from permissions where membership_type_code = 'STAFF' and actions = 'view_all_products_launcher'")
    op.execute("delete from permissions where membership_type_code = 'MAXIMUS_STAFF' and actions = 'view_all_products_launcher'")
    op.execute("delete from permissions where membership_type_code = 'CC_STAFF' and actions = 'view_all_products_launcher'")
