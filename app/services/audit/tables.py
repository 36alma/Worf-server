"""Az audit táblák írható oszlopai. Szándékosan nem `Base` modellek: a sémát nem az Alembic kezeli,
és az appnak csak oszlopszintű INSERT joga van (`RETURNING` sem kérhető)."""
from sqlalchemy import Column, Integer, LargeBinary, MetaData, SmallInteger, Table, Text, UUID, DateTime
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

_metadata = MetaData(schema="audit")

events = Table(
    "events", _metadata,
    Column("id", UUID(True)), Column("category", Text), Column("action", Text), Column("outcome", Text),
    Column("actor_type", Text), Column("actor_subject", UUID(True)), Column("client_id", Text),
    Column("target_type", Text), Column("target_id", UUID(True)), Column("group_id", UUID(True)),
    Column("request_id", UUID(True)), Column("changed_fields", ARRAY(Text)), Column("reason", Text),
    Column("details", JSONB), Column("count", Integer), Column("ip_commitment", LargeBinary),
    Column("reported_at", DateTime(True)),
    implicit_returning=False,
)

event_ips = Table(
    "event_ips", _metadata,
    Column("event_id", UUID(True)), Column("subject_id", UUID(True)), Column("ip_sealed", LargeBinary),
    Column("ip_hmac", LargeBinary), Column("key_version", SmallInteger),
    implicit_returning=False,
)
