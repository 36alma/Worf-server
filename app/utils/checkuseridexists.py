from db.session import SessionLocal
from models import user_model
class CheckUserIdExists():
    """
    Felhasználó azonosítójának ellenőrzése.
    Args:
        user_id: str
    Returns:
        bool
    """
    def __new__(cls,user_id:str) -> bool:
        with SessionLocal() as Session:
            db_user = Session.query(user_model.User).filter(user_model.User.id == user_id).first()
            if db_user:
                return True
            else:
                return False