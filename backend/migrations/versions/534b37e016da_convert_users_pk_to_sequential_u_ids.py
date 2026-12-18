"""convert_users_pk_to_sequential_u_ids

Revision ID: 534b37e016da
Revises: 235897a72711
Create Date: 2026-12-18 15:31:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "534b37e016da"
down_revision: Union[str, Sequence[str], None] = "235897a72711"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

USER_FOREIGN_KEYS = [
    ("platform_admins", "user_id", "platform_admins_user_id_fkey", "RESTRICT"),
    (
        "platform_admins",
        "granted_by_user_id",
        "platform_admins_granted_by_user_id_fkey",
        "SET NULL",
    ),
    ("tenants", "created_by_user_id", "tenants_created_by_user_id_fkey", "RESTRICT"),
    (
        "organization_requests",
        "requested_by_user_id",
        "organization_requests_requested_by_user_id_fkey",
        "RESTRICT",
    ),
    (
        "organization_requests",
        "reviewed_by_user_id",
        "organization_requests_reviewed_by_user_id_fkey",
        "SET NULL",
    ),
    ("memberships", "user_id", "memberships_user_id_fkey", "RESTRICT"),
    (
        "invitations",
        "invited_by_user_id",
        "invitations_invited_by_user_id_fkey",
        "RESTRICT",
    ),
    (
        "invitations",
        "accepted_by_user_id",
        "invitations_accepted_by_user_id_fkey",
        "SET NULL",
    ),
    ("audit_log", "actor_user_id", "audit_log_actor_user_id_fkey", "SET NULL"),
]


def upgrade() -> None:
    """Safely convert users.id and all referencing foreign keys from UUID to sequential U001 IDs."""
    # Ensure sequence and generator function exist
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

    # Build deterministic old UUID -> new U001 mapping table
    op.execute(
        """
        CREATE TEMP TABLE _user_id_migration_map (
            old_id UUID PRIMARY KEY,
            new_id VARCHAR(20) UNIQUE NOT NULL
        ) ON COMMIT DROP;
        """
    )
    op.execute(
        """
        WITH ordered_users AS (
            SELECT
                id,
                COALESCE(
                    NULLIF(user_code, ''),
                    'U' || LPAD(
                        (ROW_NUMBER() OVER (ORDER BY created_at ASC, id ASC))::text,
                        GREATEST(3, LENGTH((ROW_NUMBER() OVER (ORDER BY created_at ASC, id ASC))::text)),
                        '0'
                    )
                ) AS target_id
            FROM users
        )
        INSERT INTO _user_id_migration_map (old_id, new_id)
        SELECT id, target_id FROM ordered_users;
        """
    )

    # Drop all foreign key constraints referencing users.id
    for table_name, _, constraint_name, _ in USER_FOREIGN_KEYS:
        op.execute(
            f'ALTER TABLE "{table_name}" DROP CONSTRAINT IF EXISTS "{constraint_name}";'
        )

    # Convert every referencing FK column to VARCHAR(36), remap UUID -> U001, then tighten to VARCHAR(20)
    for table_name, col_name, _, _ in USER_FOREIGN_KEYS:
        op.execute(
            f"""
            ALTER TABLE "{table_name}"
            ALTER COLUMN "{col_name}" TYPE VARCHAR(36)
            USING "{col_name}"::text;
            """
        )
        op.execute(
            f"""
            UPDATE "{table_name}" t
            SET "{col_name}" = m.new_id
            FROM _user_id_migration_map m
            WHERE t."{col_name}" = m.old_id::text;
            """
        )
        op.execute(
            f"""
            ALTER TABLE "{table_name}"
            ALTER COLUMN "{col_name}" TYPE VARCHAR(20);
            """
        )

    # Convert users.id primary key to VARCHAR(20) with generate_user_code() default
    op.execute('ALTER TABLE users DROP CONSTRAINT IF EXISTS users_pkey;')
    op.execute(
        """
        ALTER TABLE users
        ALTER COLUMN id TYPE VARCHAR(36)
        USING id::text;
        """
    )
    op.execute(
        """
        UPDATE users u
        SET id = m.new_id
        FROM _user_id_migration_map m
        WHERE u.id = m.old_id::text;
        """
    )
    op.execute("ALTER TABLE users ALTER COLUMN id TYPE VARCHAR(20);")
    op.execute(
        "ALTER TABLE users ALTER COLUMN id SET DEFAULT generate_user_code();"
    )
    op.execute('ALTER TABLE users ADD CONSTRAINT users_pkey PRIMARY KEY (id);')

    # Remove redundant user_code column now that users.id itself holds U001, U002, ...
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS uq_users_user_code;")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS user_code;")

    # Recreate all foreign key constraints referencing users.id
    for table_name, col_name, constraint_name, on_delete in USER_FOREIGN_KEYS:
        op.execute(
            f"""
            ALTER TABLE "{table_name}"
            ADD CONSTRAINT "{constraint_name}"
            FOREIGN KEY ("{col_name}") REFERENCES users(id) ON DELETE {on_delete};
            """
        )

    # Sync sequence to continue from the highest assigned numeric suffix
    op.execute(
        """
        SELECT setval(
            'user_code_seq',
            GREATEST(
                COALESCE(
                    (SELECT MAX(SUBSTRING(id FROM 2)::bigint)
                     FROM users
                     WHERE id ~ '^U[0-9]+$'),
                    0
                ),
                1
            ),
            EXISTS (SELECT 1 FROM users)
        );
        """
    )


def downgrade() -> None:
    """Revert users.id and referencing foreign keys back to UUID while preserving user_code."""
    op.execute(
        """
        CREATE TEMP TABLE _user_id_revert_map (
            old_id VARCHAR(20) PRIMARY KEY,
            new_uuid UUID UNIQUE NOT NULL
        ) ON COMMIT DROP;
        """
    )
    op.execute(
        """
        INSERT INTO _user_id_revert_map (old_id, new_uuid)
        SELECT id, gen_random_uuid() FROM users;
        """
    )

    for table_name, _, constraint_name, _ in USER_FOREIGN_KEYS:
        op.execute(
            f'ALTER TABLE "{table_name}" DROP CONSTRAINT IF EXISTS "{constraint_name}";'
        )

    op.execute(
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS user_code VARCHAR(20);"
    )
    op.execute("UPDATE users SET user_code = id WHERE user_code IS NULL;")

    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_pkey;")
    op.execute("ALTER TABLE users ALTER COLUMN id DROP DEFAULT;")
    op.execute(
        """
        UPDATE users u
        SET id = m.new_uuid::text
        FROM _user_id_revert_map m
        WHERE u.id = m.old_id;
        """
    )
    op.execute("ALTER TABLE users ALTER COLUMN id TYPE UUID USING id::uuid;")
    op.execute("ALTER TABLE users ADD CONSTRAINT users_pkey PRIMARY KEY (id);")
    op.execute("ALTER TABLE users ALTER COLUMN user_code SET NOT NULL;")
    op.execute(
        "ALTER TABLE users ALTER COLUMN user_code SET DEFAULT generate_user_code();"
    )
    op.execute(
        "ALTER TABLE users ADD CONSTRAINT uq_users_user_code UNIQUE (user_code);"
    )

    for table_name, col_name, constraint_name, on_delete in USER_FOREIGN_KEYS:
        op.execute(
            f"""
            UPDATE "{table_name}" t
            SET "{col_name}" = m.new_uuid::text
            FROM _user_id_revert_map m
            WHERE t."{col_name}" = m.old_id;
            """
        )
        op.execute(
            f"""
            ALTER TABLE "{table_name}"
            ALTER COLUMN "{col_name}" TYPE UUID
            USING "{col_name}"::uuid;
            """
        )
        op.execute(
            f"""
            ALTER TABLE "{table_name}"
            ADD CONSTRAINT "{constraint_name}"
            FOREIGN KEY ("{col_name}") REFERENCES users(id) ON DELETE {on_delete};
            """
        )
