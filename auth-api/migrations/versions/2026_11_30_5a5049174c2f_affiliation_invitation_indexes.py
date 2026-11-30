"""Add indexes for batch affiliation invitation lookups

- ix_affiliation_invitations_token: accept looks up every pending invitation sharing a token.
- ix_affiliation_invitations_recipient_email_status: send looks up pending invitations per recipient email.

Revision ID: 5a5049174c2f
Revises: c4e8f1a2b9d6
Create Date: 2026-11-30 09:00:00.000000

"""

from alembic import op

# revision identifiers, used by Alembic.
revision = "5a5049174c2f"
down_revision = "c4e8f1a2b9d6"
branch_labels = None
depends_on = None

TABLE = "affiliation_invitations"
TOKEN_INDEX = "ix_affiliation_invitations_token"
RECIPIENT_STATUS_INDEX = "ix_affiliation_invitations_recipient_email_status"


def upgrade():
    op.create_index(TOKEN_INDEX, TABLE, ["token"], unique=False)
    op.create_index(RECIPIENT_STATUS_INDEX, TABLE, ["recipient_email", "invitation_status_code"], unique=False)


def downgrade():
    op.drop_index(RECIPIENT_STATUS_INDEX, table_name=TABLE)
    op.drop_index(TOKEN_INDEX, table_name=TABLE)
