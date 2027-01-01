"""Queue published documents and revoke obsolete leases. Retain historical rows."""

from alembic import op

revision = "ab0400000004"
down_revision = "ab0400000003"

DOC = "current_version_id, archived, scan_status, public_title, publication_status, visibility, intended_visibility, storage_key"
VERSION = "security_report, scan_status, approved_at, storage_key"


def triggers(public):
    for table, columns in [
        ("documents", DOC + (", extraction_status, origin" if public else "")),
        (
            "document_versions",
            VERSION
            + (
                ", extraction_status, processing_status, is_current_published, checksum_sha256"
                if public
                else ""
            ),
        ),
    ]:
        op.execute(f"DROP TRIGGER ai_changed ON {table}")
        fn = "ai_public_enqueue" if public else "ai_enqueue"
        op.execute(
            f"CREATE TRIGGER ai_changed AFTER INSERT OR UPDATE OF {columns} ON {table} FOR EACH ROW EXECUTE FUNCTION {fn}()"
        )


def upgrade():
    op.execute("DROP TRIGGER ai_changed ON submission_documents")
    op.execute("""
    UPDATE ai_indexes SET status='RESTRICTED', pending_pages=NULL, lease=NULL, cloud_version=NULL
    WHERE attachment_id IS NOT NULL OR NOT EXISTS (
      SELECT FROM documents d WHERE d.id=ai_indexes.document_id AND d.origin='member'
      AND d.publication_status='published' AND d.intended_visibility='public'
      AND NOT d.archived AND d.visibility IN ('public_anonymous','public_authenticated'))
    """)
    op.execute("""
    CREATE FUNCTION ai_public_enqueue() RETURNS trigger LANGUAGE plpgsql AS $$
    DECLARE doc varchar; org varchar;
    BEGIN
      IF TG_TABLE_NAME='tenants' THEN
        org := NEW.id;
      ELSIF TG_TABLE_NAME='documents' THEN
        doc := NEW.id;
      ELSE
        SELECT id INTO doc FROM documents WHERE current_version_id=NEW.id;
        IF doc IS NULL THEN RETURN NEW; END IF;
      END IF;
      INSERT INTO ai_indexes(document_id)
        SELECT d.id FROM documents d
        WHERE (d.id=doc OR d.tenant_id=org)
          AND ((d.origin='member' AND d.publication_status='published'
                AND d.intended_visibility='public' AND NOT d.archived
                AND d.visibility IN ('public_anonymous','public_authenticated'))
               OR EXISTS (SELECT FROM ai_indexes k WHERE k.document_id=d.id))
      ON CONFLICT (document_id) DO UPDATE SET
        status=CASE WHEN ai_indexes.excluded THEN 'RESTRICTED' ELSE 'OUTDATED' END,
        lease=NULL, attempts=0, due=now(), error=NULL, cloud_version=NULL;
      RETURN NEW;
    END $$""")
    triggers(True)
    op.execute("""CREATE TRIGGER ai_changed AFTER UPDATE OF status, verification,
      public_portal_enabled, public_discoverable, allow_anonymous_reading ON tenants
      FOR EACH ROW EXECUTE FUNCTION ai_public_enqueue()""")
    op.create_index(
        "ai_chat_history",
        "ai_conversations",
        ["tenant_id", "user_id", "scope", "updated"],
    )


def downgrade():
    op.drop_index("ai_chat_history", table_name="ai_conversations")
    op.execute("DROP TRIGGER ai_changed ON tenants")
    triggers(False)
    op.execute("DROP FUNCTION ai_public_enqueue()")
    op.execute("""CREATE TRIGGER ai_changed AFTER INSERT OR UPDATE OF current, security,
        security_report, storage_key ON submission_documents FOR EACH ROW EXECUTE FUNCTION ai_enqueue()""")
