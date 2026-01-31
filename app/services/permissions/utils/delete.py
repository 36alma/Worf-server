from uuid import UUID
from db.session import SessionLocal
from models import permission_model
from core import RecordNotFoundError,DatabaseError,logger
from sqlalchemy.exc import SQLAlchemyError

class DeletePermission():
    def __new__(cls,ip:str,permission_id:UUID):
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    db_permission = Session.query(permission_model.Permission).filter(permission_model.Permission.id == permission_id).first()
                    if db_permission:
                        Session.delete(db_permission)
                        logger.info(ip=ip,e="")
                    else:
                        raise RecordNotFoundError(ip=ip,message=f"")
            except SQLAlchemyError:
                raise DatabaseError(ip=ip,message=f"")