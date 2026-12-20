import datetime
from models import post_model
from uuid import UUID
from db.session import SessionLocal
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from core import DatabaseError, DatabaseRecordError, ValidationError, MissingPrerequisites, logger


class CreatePost():
    """
    Új bejegyzés létrehozását végző szolgáltató osztály.

    Az osztály egyetlen felelőssége a bejegyzés adataiból új rekord készítése
    és tranzakcióban történő mentése. Emellett központosítja az üzleti
    validációt és az adatbázis-kivételek domain szintű hibákká alakítását.

    Fontos: a létrehozás a `__new__` metódusban történik, ezért a
    `CreatePost(...)` hívás nem osztálypéldányt, hanem a létrehozott bejegyzés
    azonosítóját adja vissza.

    Mikor és miért használjuk:
        - amikor új bejegyzést kell menteni egységes módon;
        - amikor fontos a tranzakciós mentés és a konzisztens hibakezelés;
        - amikor egy központi ponton szeretnénk kezelni a globális/csoportos
          bejegyzések validációját.
    """
    def __new__(cls, ip: str, title: str, content: str, is_global: bool, group_id: UUID | None, category_id: UUID | None, author_id: UUID, status: str = "published",  # type: ignore[misc]
                publish_at: datetime.datetime | None = None, expires_at: datetime.datetime | None = None,
                comments_enabled: bool = True):
        """
        Új bejegyzést hoz létre az adatbázisban.

        Args:
            ip (str): A kérés forrás IP-címe naplózáshoz és hibakontextushoz.
                Kötelező paraméter.
            title (str): A bejegyzés címe. Kötelező paraméter.
            content (str): A bejegyzés tartalma. Kötelező paraméter.
            is_global (bool): A bejegyzés globális státusza. Kötelező paraméter.
            group_id (UUID | None): Csoport azonosító. Opcionális érték
                (`None` is megengedett), nincs megadott alapértelmezett
                paraméterérték.
            category_id (UUID): Kategória azonosító. Kötelező paraméter.
            author_id (UUID): Szerző azonosító. Kötelező paraméter.
            status (str): Állapot (`draft`/`scheduled`/`published`/`archived`). Alapértelmezett: `published`.
            publish_at (datetime | None): Időzített publikálás ideje (`status="scheduled"` esetén).
            expires_at (datetime | None): Lejárat; ekkor a publikált bejegyzés archiválódik.

        Returns:
            UUID: A sikeresen létrehozott bejegyzés azonosítója.

        Raises:
            ValidationError: Ha a bejegyzés globális (`is_global=True`) és
                `group_id` UUID értéket kap.
            MissingPrerequisites: Ha a bejegyzés nem globális
                (`is_global=False`) és `group_id` nem `None`.
            DatabaseRecordError: Ha integritási sérülés történik mentés közben.
            DatabaseError: Minden egyéb SQLAlchemy adatbázishiba esetén.

        Example:
            >>> from uuid import UUID
            >>> try:
            ...     post_id = CreatePost(
            ...         ip="192.168.1.15",
            ...         title="Első poszt",
            ...         content="Minta tartalom",
            ...         is_global=True,
            ...         group_id=None,
            ...         category_id=UUID("11111111-1111-1111-1111-111111111111"),
            ...         author_id=UUID("22222222-2222-2222-2222-222222222222"),
            ...     )
            ...     print(f"Létrehozott azonosító: {post_id}")
            ... except (ValidationError, MissingPrerequisites) as exc:
            ...     print(f"Validációs hiba: {exc}")
            ... except (DatabaseRecordError, DatabaseError) as exc:
            ...     print(f"Adatbázishiba: {exc}")
        """
        logger.debug(False, {"is_global": is_global, "has_group_id": group_id is not None, "group_id_type": type(group_id).__name__, "is_global_type": type(is_global).__name__}, "Bejegyzés létrehozás paraméterei.")
        if is_global and isinstance(group_id, UUID):
            raise ValidationError(
                ip=ip, message="A globális bejegyzésnek nem lehet csoporthoz kötni.", extra={})
        if not is_global and group_id is None:
            raise MissingPrerequisites(
                ip=ip, message="Ha nem globális bejegyzést hoz létre, akkor a csoport azonosítója nem lehet None.", extra={})
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    new_post = post_model.Post(
                        title=title,
                        content=content,
                        is_global=is_global,
                        group_id=group_id,
                        category_id=category_id,
                        author_id=author_id,
                        status=status,
                        publish_at=publish_at,
                        expires_at=expires_at,
                        comments_enabled=comments_enabled,
                    )
                    Session.add(new_post)
                    Session.flush()
                    logger.info(ip, {"author_id": str(author_id), "post_id": str(new_post.id)}, "Bejegyzés létrehozva.")
                    return new_post.id
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip, message="Sikertelen bejegyzés létrehozás: integritási szabály sérül.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)})
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message="Váratlan adatbázishiba a bejegyzés létrehozásakor.",
                extra={"error_type": type(exc).__name__, "error_message": str(exc)})
