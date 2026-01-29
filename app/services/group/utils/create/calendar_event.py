import datetime
from db.session import SessionLocal
from models import group_calendar_event_model 
from core import DatabaseRecordError,DatabaseError
from sqlalchemy.exc import SQLAlchemyError,IntegrityError
from uuid import UUID
from enum import Enum

class AllowedOptions(Enum):
    SINGLE = "SINGLE"
    SERIES = "SERIES"
    EXCEPTION = "EXCEPTION"

class CreateGroupEvent():
    def __new__(
        cls,
        ip:str,
        calendar_id:UUID,
        kind:AllowedOptions,
        name:str,
        parent_id:UUID|None=None,
        location:str|None=None,
        all_day:bool=False,
        start_at:datetime.datetime|None=None,
        end_at:datetime.datetime|None=None,
        rrule:str|None=None,
        until_at:datetime.datetime|None =None,
        count_n:int|None=None,
        original_start_at:datetime.datetime|None=None,
        is_cancelled:bool=False,
        timezone:str="Europe/Budapest"):
        pass