"""convert_tenants_to_sequential_t_and_o_ids

Revision ID: 0efb495827bc
Revises: 58b0648886ca
Create Date: 2026-12-18 21:58:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0efb495827bc"
down_revision: Union[str, Sequence[str], None] = "58b0648886ca"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TENANT_FOREIGN_KEYS = [
    (
        "organization_requests",
        "approved_tenant_id",
        "organization_requests_approved_tenant_id_fkey",
        "RESTRICT",
    ),
    ("memberships", "tenant_id", "memberships_tenant_id_fkey", "RESTRICT"),
    ("invitations", "tenant_id", "invitations_tenant_id_fkey", "RESTRICT"),
    ("audit_log", "tenant_id", "audit_log_tenant_id_fkey", "RESTRICT"),
]


def upgrade() -> None:
    """Safely convert tenants.id to T001 and add organization_id O001 with sequences."""
    op.execute(
        "CREATE SEQUENCE IF NOT EXISTS tenant_id_seq START WITH 1 INCREMENT BY 1;"
    )
    op.execute(
        "CREATE SEQUENCE IF NOT EXISTS organization_id_seq START WITH 1 INCREMENT BY 1;"
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION generate_tenant_id()
        RETURNS TEXT AS $$
        DECLARE
            seq_val BIGINT;
        BEGIN
            seq_val := nextval('tenant_id_seq');
            RETURN 'T' || LPAD(seq_val::text, GREATEST(3, LENGTH(seq_val::text)), '0');
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION generate_organization_id()
        RETURNS TEXT AS $$
        DECLARE
            seq_val BIGINT;
        BEGIN
            seq_val := nextval('organization_id_seq');
            RETURN 'O' || LPAD(seq_val::text, GREATEST(3, LENGTH(seq_val::text)), '0');
        END;
        $$ LANGUAGE plpgsql;
        """
    )

    # Build deterministic old UUID -> T001 / O001 mapping for existing records
    op.execute(
        """
        CREATE TEMP TABLE _tenant_id_migration_map (
            old_id UUID PRIMARY KEY,
            new_tenant_id VARCHAR(20) UNIQUE NOT NULL,
            new_org_id VARCHAR(20) UNIQUE NOT NULL
        ) ON COMMIT DROP;
        """
    )
    op.execute(
        """
        WITH ordered_tenants AS (
            SELECT
                id,
                ROW_NUMBER() OVER (ORDER BY created_at ASC, id ASC) AS rn
            FROM tenants
        )
        INSERT INTO _tenant_id_migration_map (old_id, new_tenant_id, new_org_id)
        SELECT
            id,
            'T' || LPAD(rn::text, GREATEST(3, LENGTH(rn::text)), '0'),
            'O' || LPAD(rn::text, GREATEST(3, LENGTH(rn::text)), '0')
        FROM ordered_tenants;
        """
    )

    # Drop all foreign key constraints referencing tenants.id
    for table_name, _, constraint_name, _ in TENANT_FOREIGN_KEYS:
        op.execute(
            f'ALTER TABLE "{table_name}" DROP CONSTRAINT IF EXISTS "{constraint_name}";'
        )

    # Remap FK columns from UUID -> VARCHAR(36) -> T001 -> VARCHAR(20)
    for table_name, col_name, _, _ in TENANT_FOREIGN_KEYS:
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
            SET "{col_name}" = m.new_tenant_id
            FROM _tenant_id_migration_map m
            WHERE t."{col_name}" = m.old_id::text;
            """
        )
        op.execute(
            f"""
            ALTER TABLE "{table_name}"
            ALTER COLUMN "{col_name}" TYPE VARCHAR(20);
            """
        )

    # Preserve audit_log.entity_id references for tenant entities
    op.execute(
        """
        UPDATE audit_log a
        SET entity_id = m.new_tenant_id
        FROM _tenant_id_migration_map m
        WHERE a.entity_type = 'tenant' AND a.entity_id = m.old_id::text;
        """
    )

    # Convert tenants.id to VARCHAR(20) T001 and add tenants.organization_id VARCHAR(20) O001
    op.execute("ALTER TABLE tenants DROP CONSTRAINT IF EXISTS tenants_pkey;")
    op.execute("ALTER TABLE tenants ALTER COLUMN id TYPE VARCHAR(36) USING id::text;")
    op.execute(
        """
        UPDATE tenants t
        SET id = m.new_tenant_id
        FROM _tenant_id_migration_map m
        WHERE t.id = m.old_id::text;
        """
    )
    op.execute("ALTER TABLE tenants ALTER COLUMN id TYPE VARCHAR(20);")
    op.execute("ALTER TABLE tenants ALTER COLUMN id SET DEFAULT generate_tenant_id();")
    op.execute("ALTER TABLE tenants ADD CONSTRAINT tenants_pkey PRIMARY KEY (id);")

    op.add_column(
        "tenants",
        sa.Column("organization_id", sa.String(length=20), nullable=True),
    )
    op.execute(
        """
        UPDATE tenants t
        SET organization_id = m.new_org_id
        FROM _tenant_id_migration_map m
        WHERE t.id = m.new_tenant_id;
        """
    )
    op.alter_column(
        "tenants",
        "organization_id",
        existing_type=sa.String(length=20),
        nullable=False,
        server_default=sa.text("generate_organization_id()"),
    )
    op.create_unique_constraint(
        "uq_tenants_organization_id", "tenants", ["organization_id"]
    )

    # Recreate all referencing foreign keys
    for table_name, col_name, constraint_name, on_delete in TENANT_FOREIGN_KEYS:
        op.execute(
            f"""
            ALTER TABLE "{table_name}"
            ADD CONSTRAINT "{constraint_name}"
            FOREIGN KEY ("{col_name}") REFERENCES tenants(id) ON DELETE {on_delete};
            """
        )

    # Sync both sequences to continue from the highest assigned numeric suffix
    op.execute(
        """
        SELECT setval(
            'tenant_id_seq',
            GREATEST(
                COALESCE(
                    (SELECT MAX(SUBSTRING(id FROM 2)::bigint)
                     FROM tenants
                     WHERE id ~ '^T[0-9]+$'),
                    0
                ),
                1
            ),
            EXISTS (SELECT 1 FROM tenants)
        );
        """
    )
    op.execute(
        """
        SELECT setval(
            'organization_id_seq',
            GREATEST(
                COALESCE(
                    (SELECT MAX(SUBSTRING(organization_id FROM 2)::bigint)
                     FROM tenants
                     WHERE organization_id ~ '^O[0-9]+$'),
                    0
                ),
                1
            ),
            EXISTS (SELECT 1 FROM tenants)
        );
        """
    )


def downgrade() -> None:
    """Revert tenants.id and referencing FKs back to UUID and drop organization_id."""
    op.execute(
        """
        CREATE TEMP TABLE _tenant_id_revert_map (
            old_tenant_id VARCHAR(20) PRIMARY KEY,
            new_uuid UUID UNIQUE NOT NULL
        ) ON COMMIT DROP;
        """
    )
    op.execute(
        """
        INSERT INTO _tenant_id_revert_map (old_tenant_id, new_uuid)
        SELECT id, gen_random_uuid() FROM tenants;
        """
    )

    for table_name, _, constraint_name, _ in TENANT_FOREIGN_KEYS:
        op.execute(
            f'ALTER TABLE "{table_name}" DROP CONSTRAINT IF EXISTS "{constraint_name}";'
        )

    op.drop_constraint("uq_tenants_organization_id", "tenants", type_="unique")
    op.drop_column("tenants", "organization_id")

    op.execute("ALTER TABLE tenants DROP CONSTRAINT IF EXISTS tenants_pkey;")
    op.execute("ALTER TABLE tenants ALTER COLUMN id DROP DEFAULT;")
    op.execute(
        """
        UPDATE tenants t
        SET id = m.new_uuid::text
        FROM _tenant_id_revert_map m
        WHERE t.id = m.old_tenant_id;
        """
    )
    op.execute("ALTER TABLE tenants ALTER COLUMN id TYPE UUID USING id::uuid;")
    op.execute("ALTER TABLE tenants ADD CONSTRAINT tenants_pkey PRIMARY KEY (id);")

    for table_name, col_name, constraint_name, on_delete in TENANT_FOREIGN_KEYS:
        op.execute(
            f"""
            UPDATE "{table_name}" t
            SET "{col_name}" = m.new_uuid::text
            FROM _tenant_id_revert_map m
            WHERE t."{col_name}" = m.old_tenant_id;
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
            FOREIGN KEY ("{col_name}") REFERENCES tenants(id) ON DELETE {on_delete};
            """
        )

    op.execute("DROP FUNCTION IF EXISTS generate_organization_id();")
    op.execute("DROP FUNCTION IF EXISTS generate_tenant_id();")
    op.execute("DROP SEQUENCE IF EXISTS organization_id_seq;")
    op.execute("DROP SEQUENCE IF EXISTS tenant_id_seq;")
