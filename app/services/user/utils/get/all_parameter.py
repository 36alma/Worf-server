from models import user_model
from db.session import SessionLocal
from sqlalchemy.exc import SQLAlchemyError
from core import DatabaseError


class GetUserAllParameter():
    def __new__(cls):
        with Session