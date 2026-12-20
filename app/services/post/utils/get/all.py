from uuid import UUID

from sqlalchemy.exc import SQLAlchemyError
from db.session import SessionLocal
from core import DatabaseError, RecordNotFoundError
from models import post_model
from schemas.JSON.post.postdb_schema import PostDBSCHEMA


class GetAllParameter():
    """
    Egy bejegyzés adatainak lekérdezését végző segédosztály azonosító alapján.

    Ez az osztály egyetlen, központi helyre szervezi a "post by id" lekérdezési logikát:
    - adatbázis session nyitása és tranzakciókezelés,
    - rekord betöltése `post_id` alapján,
    - ORM objektum átalakítása `PostDBSCHEMA` sémára,
    - egységes hibakezelés domain-specifikus kivételekkel.

    Mikor és miért használjuk:
    - akkor, amikor egy konkrét bejegyzés teljes adatára van szükség (pl. API GET endpoint),
    - hogy az üzleti réteg ne kezeljen közvetlen SQLAlchemy hibákat,
    - hogy egységes, naplózható és kliens felé is értelmezhető hibákat kapjunk.

    Milyen problémát old meg:
    - megszünteti a duplikált lekérdezési/hakezelési kódot,
    - biztosítja, hogy "nem található" és "adatbázis hiba" eset külön legyen kezelve.

    Megjegyzés:
    - Az osztály nem klasszikus példányosítással működik (`__init__`), hanem `__new__`
      metódusban közvetlenül a `PostDBSCHEMA` objektumot adja vissza.
    """
    def __new__(cls, ip: str, post_id: UUID, include_deleted: bool = False):  # type: ignore[misc]
        """
        Bejegyzés lekérdezése azonosító alapján, és séma objektum visszaadása.

        Args:
            ip (str): A hívó kliens IP címe.
                Kötelező paraméter. Hibák esetén a kivétel kontextusába kerül.
            post_id (UUID): A lekérdezendő bejegyzés egyedi azonosítója.
            include_deleted (bool): True esetén a kukába helyezett bejegyzést is visszaadja. Alapértelmezett: False.
                Kötelező paraméter. Nincs alapértelmezett értéke.

        Returns:
            PostDBSCHEMA: A megtalált bejegyzés adatai séma objektumként
            (`title`, `content`, `is_global`, `group_id`, `category_id`,
            `author_id`, `created_at`, `updated_at`, `status`).

        Raises:
            RecordNotFoundError: Ha a megadott `post_id`-hoz nem tartozik bejegyzés.
            DatabaseError: Bármely SQLAlchemy adatbázis hiba esetén
                (pl. kapcsolat, tranzakció, lekérdezés feldolgozási hiba).
        """
        with SessionLocal() as Session:
            try:
                with Session.begin():
                    query = Session.query(post_model.Post).filter(post_model.Post.id == post_id)
                    if not include_deleted:
                        query = query.filter(post_model.Post.deleted_at.is_(None))
                    db_post = query.first()
                    if db_post:
                        post = PostDBSCHEMA(
                            id=db_post.id,
                            title=db_post.title,
                            content=db_post.content,
                            is_global=db_post.is_global,
                            group_id=db_post.group_id,
                            category_id=db_post.category_id,
                            author_id=db_post.author_id,
                            created_at=db_post.created_at,
                            updated_at=db_post.updated_at,
                            status=db_post.status,
                            is_pinned=db_post.is_pinned,
                            deleted_at=db_post.deleted_at,
                            deleted_by=db_post.deleted_by,
                            publish_at=db_post.publish_at,
                            expires_at=db_post.expires_at,
                            comments_enabled=db_post.comments_enabled)
                    else:
                        raise RecordNotFoundError(
                            ip=ip, message="Bejegyzés nem található.", extra={"post_id": str(post_id)})
            except SQLAlchemyError as exc:
                raise DatabaseError(
                    ip=ip, message="Váratlan adatbázishiba a bejegyzés lekérdezésekor.",
                    extra={"error_type": type(exc).__name__, "post_id": str(post_id), "error_message": str(exc)})
        return post
