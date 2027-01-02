"""`system.migrated`: a `migrate` konténernek nincs joga az auditba írni, ezért az app jegyzi fel induláskor."""
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from core import logger
from db.session import SessionLocal
from models import system_state_model
from services.audit import writer as audit
from services.audit.actions import AuditAction

State = system_state_model.SystemState
_KEY = "migrated_revision"


def record_migration() -> None:
    try:
        with SessionLocal() as db:
            revision = str(db.execute(text("SELECT version_num FROM alembic_version")).scalar_one())
            state = db.query(State).filter(State.key == _KEY).with_for_update().first()
            if state is not None and state.value == revision:
                return
            if state is None:
                db.add(State(key=_KEY, value=revision))
            else:
                state.value = revision
            # az esemény és a jelző egy tranzakcióban: vagy mindkettő megvan, vagy a következő indulás pótolja
            audit.record(db, AuditAction.SYSTEM_MIGRATED, actor_type="system", details={"revision": revision})
            db.commit()
    except IntegrityError:
        logger.info(True, {}, "A sémaverziót egy másik folyamat már feljegyezte.")
