"""add_sequential_user_code_to_users

Revision ID: 235897a72711
Revises: c3fedb622fcb
Create Date: 2026-12-18 15:21:42.911045

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '235897a72711'
down_revision: Union[str, Sequence[str], None] = 'c3fedb622fcb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema to add PostgreSQL-sequence-backed sequential user_code."""
    op.execute(
        "CREATE SEQUENCE IF NOT EXISTS user_code_seq START WITH 1 INCREMENT BY 1;"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION generate_user_code()
        RETURNS TEXT AS $$
        DECLARE
            seq_val BIGINT;
        BEGIN
            seq_val := nextval('user_code_seq');
            RETURN 'U' || LPAD(seq_val::text, GREATEST(3, LENGTH(seq_val::text)), '0');
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    op.add_column(
        "users",
        sa.Column("user_code", sa.String(length=20), nullable=True),
    )

    # Backfill existing users deterministically in creation order
    op.execute(
        """
        WITH ordered_users AS (
            SELECT id, ROW_NUMBER() OVER (ORDER BY created_at ASC, id ASC) AS rn
            FROM users
            WHERE user_code IS NULL
        )
        UPDATE users u
        SET user_code = 'U' || LPAD(o.rn::text, GREATEST(3, LENGTH(o.rn::text)), '0')
        FROM ordered_users o
        WHERE u.id = o.id;
        """
    )

    # Synchronize sequence so the next new user receives the next sequential ID
    op.execute(
        """
        SELECT setval(
            'user_code_seq',
            GREATEST(
                COALESCE(
                    (SELECT MAX(SUBSTRING(user_code FROM 2)::bigint)
                     FROM users
                     WHERE user_code ~ '^U[0-9]+$'),
                    0
                ),
                1
            ),
            EXISTS (SELECT 1 FROM users)
        );
        """
    )

    op.alter_column(
        "users",
        "user_code",
        existing_type=sa.String(length=20),
        nullable=False,
        server_default=sa.text("generate_user_code()"),
    )
    op.create_unique_constraint("uq_users_user_code", "users", ["user_code"])


def downgrade() -> None:
    """Downgrade schema by removing user_code and sequence."""
    op.drop_constraint("uq_users_user_code", "users", type_="unique")
    op.drop_column("users", "user_code")
    op.execute("DROP FUNCTION IF EXISTS generate_user_code();")
    op.execute("DROP SEQUENCE IF EXISTS user_code_seq;")
