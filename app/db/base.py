# app/db/base.py
from sqlalchemy.orm import DeclarativeBase

# Az ORM alap osztály, amit minden model örököl


class Base(DeclarativeBase):
    pass
