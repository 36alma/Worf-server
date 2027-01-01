"""Audit azonosító a felhasználóknak.

Az audit sémát NEM ez hozza létre (lásd scripts/audit_schema.sql), mert az nem lehet a migrátoré.

Revision ID: a4d8e2f6c1b9
Revises: e6a1c9d4b2f7
"""
from alembic import op

revision = "a4d8e2f6c1b9"
down_revision = "e6a1c9d4b2f7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE public.users ADD COLUMN audit_subject_id uuid NOT NULL DEFAULT gen_random_uuid()")
    op.execute("ALTER TABLE public.users ADD CONSTRAINT users_audit_subject_id_key UNIQUE (audit_subject_id)")
    op.execute("""
        CREATE FUNCTION public.protect_audit_subject() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'INSERT' THEN
            -- nem superuser nem választhat azonosítót; visszaállításkor (superuser) az érték megmarad
            IF NOT (SELECT rolsuper FROM pg_catalog.pg_roles WHERE rolname = current_user) THEN
              NEW.audit_subject_id := gen_random_uuid();
            END IF;
          ELSIF NEW.audit_subject_id IS DISTINCT FROM OLD.audit_subject_id THEN
            RAISE EXCEPTION 'audit_subject_id nem módosítható';
          END IF;
          RETURN NEW;
        END $$
    """)
    op.execute("CREATE TRIGGER protect_audit_subject BEFORE INSERT OR UPDATE ON public.users "
               "FOR EACH ROW EXECUTE FUNCTION public.protect_audit_subject()")


def downgrade() -> None:
    op.execute("DROP TRIGGER protect_audit_subject ON public.users")
    op.execute("DROP FUNCTION public.protect_audit_subject()")
    op.execute("ALTER TABLE public.users DROP COLUMN audit_subject_id")
