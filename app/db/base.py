# app/db/base.py
from sqlalchemy.orm import declarative_base

# Az ORM alap osztály, amit minden model örököl
Base = declarative_base()
