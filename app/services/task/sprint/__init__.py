import datetime
from typing import Literal, Optional
from uuid import UUID

from sqlalchemy.orm import Session as OrmSession

from core import GroupNotFound, RecordNotFoundError, ValidationError, config, logger
from models import TaskSprintModel
from db.session import SessionLocal
from services.group import Group
from schemas.JSON.sprint import SprintSchema


class Sprint():
    """Sprint domain szolgaltatas: letrehozas, modositas, torles es lekerdezes."""

    @staticmethod
    def _as_aware(value: datetime.datetime) -> datetime.datetime:
        """Naiv datetime értéket a konfigurált időzónával címkéz fel.

        A `task_sprint` oszlopai tz-aware-ek (`DateTime(True)`), a kliens viszont
        küldhet időzóna nélküli időbélyeget is: e nélkül a naiv és a tárolt aware
        érték összehasonlítása TypeError-t dobna.
        """
        if value.tzinfo is not None:
            return value
        localized: datetime.datetime = config.Timezone_OBJ.localize(value)
        return localized

    @classmethod
    def _validate_date_range(
        cls,
        ip: str,
        start_date: datetime.datetime,
        end_date: datetime.datetime,
    ) -> None:
        """Ellenőrzi, hogy a sprint kezdő dátuma megelőzi-e a záró dátumot."""
        if cls._as_aware(start_date) >= cls._as_aware(end_date):
            raise ValidationError(
                ip=ip,
                message=(
                    f"A sprint kezdő dátuma ({start_date}) nem lehet későbbi vagy azonos "
                    f"a záró dátumnál ({end_date})."
                ),
            )

    @staticmethod
    def _get_sprint_in_group(
        session: OrmSession,
        ip: str,
        sprint_id: UUID,
        group_id: UUID,
    ) -> TaskSprintModel:
        """Egyetlen lekérdezéssel betölti a sprintet, és ellenőrzi a csoporthoz tartozását."""
        db_sprint = session.query(TaskSprintModel).filter(
            TaskSprintModel.id == sprint_id,
            TaskSprintModel.group_id == group_id,
        ).first()
        if db_sprint is None:
            raise RecordNotFoundError(
                ip=ip,
                message=(
                    f"(SPRINT_ID:{sprint_id} GROUP_ID:{group_id}) "
                    "A sprint nem található ebben a csoportban."
                ),
            )
        return db_sprint

    def CreateSprint(
        self,
        ip: str,
        group_id: UUID,
        sprint_name: str,
        start_date: datetime.datetime,
        end_date: datetime.datetime,
        sprint_goal: str | None = None
    ) -> UUID:
        """Létrehoz egy sprintet a megadott csoportban, és visszaadja az azonosítóját."""
        if not Group().isExists(group_id):
            raise GroupNotFound(ip=ip, message="A megadott csoport nem létezik")

        self._validate_date_range(ip=ip, start_date=start_date, end_date=end_date)

        with SessionLocal() as Session:
            with Session.begin():
                sprint_model = TaskSprintModel(
                    group_id=group_id,
                    sprint_name=sprint_name,
                    sprint_goal=sprint_goal,
                    start_date=self._as_aware(start_date),
                    end_date=self._as_aware(end_date),
                )
                Session.add(sprint_model)
                Session.flush()
                sprint_id: UUID = sprint_model.id
                logger.info(ip=ip, e=f"(SPRINT_ID:{sprint_id}) Sprint létrehozva.")
        return sprint_id

    def ModifySprint(
        self,
        ip: str,
        sprint_id: UUID,
        group_id: UUID,
        sprint_name: Optional[str] = None,
        sprint_goal: Optional[str] = None,
        start_date: Optional[datetime.datetime] = None,
        end_date: Optional[datetime.datetime] = None
    ) -> list[str]:
        """Módosítja a sprint megadott mezőit, és visszaadja a ténylegesen változott mezőket."""
        with SessionLocal() as Session:
            with Session.begin():
                db_sprint = self._get_sprint_in_group(
                    session=Session, ip=ip, sprint_id=sprint_id, group_id=group_id)

                self._validate_date_range(
                    ip=ip,
                    start_date=start_date if start_date is not None else db_sprint.start_date,
                    end_date=end_date if end_date is not None else db_sprint.end_date,
                )

                modify_data: list[str] = []
                if isinstance(sprint_name, str):
                    db_sprint.sprint_name = sprint_name
                    modify_data.append("sprint_name")
                if isinstance(sprint_goal, str):
                    db_sprint.sprint_goal = sprint_goal
                    modify_data.append("sprint_goal")
                if isinstance(start_date, datetime.datetime):
                    db_sprint.start_date = self._as_aware(start_date)
                    modify_data.append("start_date")
                if isinstance(end_date, datetime.datetime):
                    db_sprint.end_date = self._as_aware(end_date)
                    modify_data.append("end_date")
                if modify_data:
                    db_sprint.modified_at = datetime.datetime.now(config.Timezone_OBJ)
                    logger.info(
                        ip=ip,
                        e=(
                            f"(SPRINT_ID:{sprint_id}) Sprint módosítva. "
                            f"Változások: {', '.join(modify_data)}"
                        ),
                    )
                return modify_data

    def DeleteSprint(self, ip: str, sprint_id: UUID, group_id: UUID) -> Literal[True]:
        """Törli a sprintet a megadott csoportból."""
        with SessionLocal() as Session:
            with Session.begin():
                db_sprint = self._get_sprint_in_group(
                    session=Session, ip=ip, sprint_id=sprint_id, group_id=group_id)
                Session.delete(db_sprint)
                logger.info(ip=ip, e=f"(SPRINT_ID:{sprint_id}) Sprint törölve.")
        return True

    def GetSprint(self, ip: str, sprint_id: UUID, group_id: UUID) -> SprintSchema:
        """Lekérdez egyetlen sprintet a megadott csoportból."""
        with SessionLocal() as Session:
            with Session.begin():
                db_sprint = self._get_sprint_in_group(
                    session=Session, ip=ip, sprint_id=sprint_id, group_id=group_id)
                logger.debug(ip=ip, e=f"(SPRINT_ID:{sprint_id}) Sprint lekérdezve.")
                return SprintSchema.model_validate(db_sprint)

    def ListSprints(self, ip: str, group_id: UUID, limit: int = 50) -> list[SprintSchema]:
        """Lekérdezi a csoport sprintjeit kezdő dátum szerint csökkenő sorrendben."""
        with SessionLocal() as Session:
            with Session.begin():
                db_sprints = (
                    Session.query(TaskSprintModel)
                    .filter(TaskSprintModel.group_id == group_id)
                    .order_by(TaskSprintModel.start_date.desc())
                    .limit(limit)
                    .all()
                )
                logger.debug(
                    ip=ip,
                    e=f"(GROUP_ID:{group_id}) {len(db_sprints)} sprint lekérdezve.")
                return [SprintSchema.model_validate(db_sprint) for db_sprint in db_sprints]
