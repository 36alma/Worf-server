import datetime
from uuid import UUID
from db.session import SessionLocal
from models import post_model
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from core import DatabaseRecordError, DatabaseError, logger, config


_FIELD_SPECS = [
    ("title", str, "A cím módosítása sikeres."),
    ("content", str, "A tartalom módosítása sikeres."),
    ("is_global", bool, "A globális jelző módosítása sikeres."),
    ("group_id", UUID, "A csoport azonosító módosítása sikeres."),
    ("category_id", UUID, "A kategória azonosító módosítása sikeres."),
    ("author_id", UUID, "A szerző azonosító módosítása sikeres."),
]


class ModifyPost():
    """
    Bejegyzés részleges módosítását végző segédosztály.

    Az osztály célja, hogy egy meglévő bejegyzésen csak a megadott mezőket
    frissítse tranzakcióbiztos módon. A hívás során kizárólag azok a mezők
    módosulnak, amelyek megfelelő típusú értéket kapnak:
    - `title`, `content`: `str`
    - `is_global`: `bool`
    - `group_id`, `category_id`, `author_id`: `UUID`

    Mikor és miért használjuk:
    - amikor a bejegyzés nem teljes cseréje, hanem célzott mezőfrissítés szükséges;
    - amikor fontos, hogy a módosítások egy adatbázis-tranzakcióban történjenek;
    - amikor egységes naplózásra és domain-specifikus kivételekre van szükség.

    Megoldott probléma:
    - központosítja a bejegyzés-módosítás üzleti logikáját;
    - kezeli az integritási és általános SQLAlchemy hibákat;
    - visszaadja, hogy pontosan mely mezők módosultak.
    """

    @staticmethod
    def _apply_field_changes(db_post, changes, fields):
        for field_name, field_type, success_msg in _FIELD_SPECS:
            value = fields.get(field_name)
            if isinstance(value, field_type):
                setattr(db_post, field_name, value)
                changes.append(success_msg)

    def __new__(  # type: ignore[misc]
        cls,
        ip: str,
        post_id: UUID,
        title: str | None = None,
        content: str | None = None,
        is_global: bool | None = None,
        group_id: UUID | None = None,
        category_id: UUID | None = None,
        author_id: UUID | None = None
    ) -> list[str] | None:
        """
        Meglévő bejegyzés mezőinek részleges frissítése.

        Megjegyzés:
            Ez az osztály `__new__` metódust használ, ezért a hívás közvetlenül
            eredményt ad vissza (nem osztálypéldányt):
            `changes = ModifyPost(...)`.

        Args:
            ip (str): Kliens vagy kérés IP-címe a naplózáshoz és hibakontextushoz.
            post_id (UUID): A módosítandó bejegyzés egyedi azonosítója.
            title (str | None, optional): Új cím. Ha `str`, frissítésre kerül.
                Alapértelmezett: `None`.
            content (str | None, optional): Új tartalom. Ha `str`, frissítésre kerül.
                Alapértelmezett: `None`.
            is_global (bool | None, optional): Új globális jelző. Ha `bool`,
                frissítésre kerül. Alapértelmezett: `None`.
            group_id (UUID | None, optional): Új csoportazonosító. Ha `UUID`,
                frissítésre kerül. Alapértelmezett: `None`.
            category_id (UUID | None, optional): Új kategóriaazonosító. Ha `UUID`,
                frissítésre kerül. Alapértelmezett: `None`.
            author_id (UUID | None, optional): Új szerzőazonosító. Ha `UUID`,
                frissítésre kerül. Alapértelmezett: `None`.

        Returns:
            list[str] | None:
            - `list[str]`: sikeres módosítás esetén a módosított mezőkről szóló
              üzenetek listája.
            - `None`: ha nem történt mezőmódosítás, vagy a bejegyzés nem található.

        Raises:
            DatabaseRecordError: Integritási sérülés esetén (pl. idegen kulcs
                vagy egyéb constraint-hiba).
            DatabaseError: Egyéb SQLAlchemy alapú adatbázishiba esetén.

        Example:
            >>> from uuid import UUID
            >>> from core import DatabaseError, DatabaseRecordError
            >>> try:
            ...     changes = ModifyPost(
            ...         ip="127.0.0.1",
            ...         post_id=UUID("11111111-1111-1111-1111-111111111111"),
            ...         title="Frissített cím",
            ...         content="Frissített tartalom",
            ...     )
            ...     if changes:
            ...         print("Módosítások:", ", ".join(changes))
            ...     else:
            ...         print("Nem történt módosítás vagy a bejegyzés nem létezik.")
            ... except DatabaseRecordError as exc:
            ...     print(f"Integritási hiba: {exc}")
            ... except DatabaseError as exc:
            ...     print(f"Adatbázishiba: {exc}")
        """
        try:
            with SessionLocal() as Session:
                with Session.begin():
                    db_post = Session.query(
                        post_model.Post).filter(
                        post_model.Post.id == post_id).first()
                    if db_post:
                        changes: list[str] = []
                        fields = {
                            "title": title,
                            "content": content,
                            "is_global": is_global,
                            "group_id": group_id,
                            "category_id": category_id,
                            "author_id": author_id,
                        }
                        cls._apply_field_changes(db_post, changes, fields)
                        if len(changes) > 0:
                            db_post.updated_at = datetime.datetime.now(config.Timezone_OBJ)
                            logger.info(
                                ip=ip, e=f"(POST_ID:{
                                    db_post.id}) Bejegyzés módosítva. Változások: {
                                    ', '.join(changes)}")
                            return changes
                        else:
                            logger.info(ip=ip, e=f"(POST_ID:{post_id}) Nem történt mezőmódosítás.")
                            return None
        except IntegrityError as exc:
            raise DatabaseRecordError(
                ip=ip,
                message=f"(POST_ID:{post_id}) Sikertelen bejegyzés módosítás: integritási szabály sérül. {exc}")
        except SQLAlchemyError as exc:
            raise DatabaseError(
                ip=ip, message=f"(POST_ID:{post_id}) Váratlan adatbázishiba a bejegyzés módosításakor: {exc}")
