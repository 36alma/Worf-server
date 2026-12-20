from uuid import UUID
from typing import List
from db.session import SessionLocal
from models import user_model, permission_model, role_permission_model
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError


class GetUsersWithPermission():
    def __new__(cls, ip: str, permission_name: str) -> List[UUID]:
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    results = Session.query(
                        user_model.User.id
                    ).join(
                        role_permission_model.RolePermission,
                        user_model.User.role_id == role_permission_model.RolePermission.role_id
                    ).join(
                        permission_model.Permission,
                        role_permission_model.RolePermission.permission_id == permission_model.Permission.id
                    ).filter(
                        permission_model.Permission.name == permission_name,
                        user_model.User.is_active == True
                    ).all()
                    return [row[0] for row in results]
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip,
                    message="Hiba a jogosultsággal rendelkező felhasználók lekérdezésekor.",
                    extra={"permission_name": permission_name, "error_type": type(exc).__name__, "error_message": str(exc)},
                )
