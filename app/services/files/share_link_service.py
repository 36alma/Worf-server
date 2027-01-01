from services.audit import writer as audit
from services.audit.actions import AuditAction
import datetime
import secrets
import uuid
from typing import Any, NoReturn

from sqlalchemy.orm import Session

from core import passwordmanger
from core.errorhandel import (
    AuthenticationError, ValidationError, RecordNotFoundError, PermissionDeniedError,
)
from db.session import SessionLocal
from models.files.files import Files
from models.files.file_share_links import FileShareLink
from schemas.IN.bearer import Bearer
from schemas.IN.files import ShareLinkCreate, ShareLinkRevoke, ShareLinkList
from services.auth.token.access.accessuserid import AccessTokenUserID
from services.auth.token.bearer import BearerValidation_Class
from services.files.main import ObjectStorageClient
from services.files.audit_service import FileAuditService
from services.files.utils.get.files_id import FileID
from services.files import access_control
from services.files.access_control import Capability

LOOKUP_ID_BYTES = 16
SECRET_BYTES = 32
REDEEM_URL_TTL = datetime.timedelta(minutes=5)


class ShareLinkService:

    def __init__(self) -> None:
        self.storage = ObjectStorageClient()
        # A file_id-vel megegyező AES-GCM kódoló: az algoritmus/kulcs generikus
        # UUID<->string átalakítást végez, nem kötődik a `files` táblához, ezért
        # a link_id (FileShareLink.id) kódolására is újrahasználható - nem kell
        # külön kulcsot bevezetni ehhez az entitáshoz.
        self.link_id_codec = FileID()
        self.file_id_codec = FileID()
        self.audit = FileAuditService()

    @staticmethod
    def _resolve_user(bearer: Bearer, ip: str) -> uuid.UUID:
        if not BearerValidation_Class(bearer=bearer, ip=ip)():
            raise AuthenticationError(message="Invalid bearer token.", extra={}, ip=ip)
        return AccessTokenUserID(ip=ip, access_token=bearer.Bearer)

    def _decode_file_id(self, encoded: str, ip: str) -> uuid.UUID:
        try:
            return self.file_id_codec.decode(encoded)
        except Exception:
            raise ValidationError(message="Invalid file ID.", extra={}, ip=ip)

    def _decode_link_id(self, encoded: str, ip: str) -> uuid.UUID:
        try:
            return self.link_id_codec.decode(encoded)
        except Exception:
            raise ValidationError(message="Invalid link ID.", extra={}, ip=ip)

    @staticmethod
    def _parse_expiration(expires_at: str | None, ip: str) -> datetime.datetime | None:
        if not expires_at:
            return None
        try:
            return datetime.datetime.fromisoformat(expires_at)
        except ValueError:
            raise ValidationError(message="Invalid expires_at format.", extra={}, ip=ip)

    @staticmethod
    def _get_file_or_404(db: Session, file_id: uuid.UUID, ip: str) -> Files:
        db_file = db.query(Files).filter(
            Files.id == file_id, Files.deleted_at.is_(None)).first()
        if not db_file:
            raise RecordNotFoundError(message="File not found.", extra={}, ip=ip)
        return db_file

    @staticmethod
    def _assert_can_manage_link(db: Session, db_file: Files, user_id: uuid.UUID, ip: str) -> None:
        """Csak a tulajdonos VAGY `can_share` jogkörrel (közvetlenül/örökölve)
        rendelkező felhasználó hozhat létre/kezelhet nyilvános linket - ugyanaz
        a szabály, mint a felhasználós/csoportos megosztásnál."""
        if access_control.owns(db, db_file, user_id):
            return
        effective = access_control.file_effective_capabilities(db, db_file, user_id)
        if Capability.SHARE not in effective:
            raise PermissionDeniedError(
                message="You do not have permission to manage sharing for this file.", extra={}, ip=ip)

    # ------------------------------------------------------------------
    # Authenticated operations
    # ------------------------------------------------------------------

    def create_share_link(self, bearer: Bearer, body: ShareLinkCreate, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        file_id = self._decode_file_id(body.file_id, ip)
        expires_at = self._parse_expiration(body.expires_at, ip)

        lookup_id = secrets.token_urlsafe(LOOKUP_ID_BYTES)
        secret = secrets.token_urlsafe(SECRET_BYTES)
        # A titkot ugyanúgy Argon2-vel hasheljük, mint a felhasználói jelszavakat
        # (`PasswordManger`) - a link tokenje funkcionálisan egy hosszú, véletlen
        # jelszó, amit sose tárolunk plaintext-ben.
        token_hash = passwordmanger.Hasher(secret)
        password_hash = passwordmanger.Hasher(body.password) if body.password else None

        with SessionLocal() as db:
            db_file = self._get_file_or_404(db, file_id, ip)
            self._assert_can_manage_link(db, db_file, user_id, ip)
            if not access_control.can_own_public_link(db, db_file, user_id):
                raise PermissionDeniedError(
                    message="Only group members can create public links for group files.", extra={}, ip=ip)

            link = FileShareLink(
                file_id=file_id,
                created_by_user_id=user_id,
                lookup_id=lookup_id,
                token_hash=token_hash,
                permission=body.permission,
                password_hash=password_hash,
                expires_at=expires_at,
            )
            db.add(link)
            db.flush()
            audit.record(db, AuditAction.SHARE_LINK_CREATED, target_type="share_link", target_id=link.id,
                         details={"resource_type": "file", "resource_id": str(file_id)})
            db.commit()
            db.refresh(link)
            link_id = link.id

        self.audit.log_action(
            file_id=file_id, user_id=user_id, action="share_link_create",
            ip_address=ip, metadata={"permission": body.permission, "has_password": str(bool(body.password))},
        )
        return {
            "link_id": self.link_id_codec.encode(link_id),
            "token": f"{lookup_id}.{secret}",
            "permission": body.permission,
            "expires_at": body.expires_at,
            "has_password": bool(body.password),
        }

    def revoke_share_link(self, bearer: Bearer, body: ShareLinkRevoke, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        link_id = self._decode_link_id(body.link_id, ip)

        with SessionLocal() as db:
            link = db.query(FileShareLink).filter(
                FileShareLink.id == link_id, FileShareLink.revoked_at.is_(None)).first()
            if not link:
                raise RecordNotFoundError(message="Share link not found.", extra={}, ip=ip)

            db_file = self._get_file_or_404(db, link.file_id, ip)
            self._assert_can_manage_link(db, db_file, user_id, ip)

            link.revoked_at = datetime.datetime.now()
            file_id = link.file_id
            audit.record_defensive(db, AuditAction.SHARE_LINK_REVOKED, target_type="share_link", target_id=link_id)
            db.commit()

        self.audit.log_action(
            file_id=file_id, user_id=user_id, action="share_link_revoke",
            ip_address=ip, metadata={"link_id": str(link_id)},
        )
        return {"status": "revoked", "link_id": body.link_id}

    def list_share_links(self, bearer: Bearer, body: ShareLinkList, ip: str) -> dict[str, Any]:
        user_id = self._resolve_user(bearer, ip)
        file_id = self._decode_file_id(body.file_id, ip)

        with SessionLocal() as db:
            db_file = self._get_file_or_404(db, file_id, ip)
            self._assert_can_manage_link(db, db_file, user_id, ip)

            links = db.query(FileShareLink).filter(
                FileShareLink.file_id == file_id,
                FileShareLink.revoked_at.is_(None),
            ).order_by(FileShareLink.created_at.desc()).all()

            items = [{
                "link_id": self.link_id_codec.encode(link.id),
                "permission": link.permission,
                "has_password": link.password_hash is not None,
                "expires_at": link.expires_at.isoformat() if link.expires_at else None,
                "created_at": link.created_at.isoformat(),
                "access_count": link.access_count,
                "last_accessed_at": (
                    link.last_accessed_at.isoformat() if link.last_accessed_at else None
                ),
            } for link in links]

            return {"file_id": body.file_id, "links": items}

    # ------------------------------------------------------------------
    # Public (unauthenticated) redemption
    # ------------------------------------------------------------------

    def redeem_share_link(self, token: str, password: str | None, ip: str) -> str:
        """Publikus, hitelesítés nélküli beváltás - nem különböztetünk meg
        "nem létezik" / "lejárt" / "visszavont" / "hibás jelszó" eseteket,
        mindegyikre ugyanaz az egységes hiba jön (információszivárgás elleni
        védelem)."""
        # SECURITY: `RecordNotFoundError.__init__` maga dobja a HTTPException-t
        # (lásd core/errorhandel.py) - NEM lehet egy példányt előre elkészíteni
        # és később `raise`-elni, mert a példányosítás azonnal kivált. Minden
        # elutasítási ponton újra kell hívni ugyanazzal az üzenettel.
        def _reject() -> NoReturn:
            raise RecordNotFoundError(message="Link is no longer valid.", extra={}, ip=ip)

        parts = token.split(".", 1)
        if len(parts) != 2:
            _reject()
        lookup_id, secret = parts

        with SessionLocal() as db:
            link = db.query(FileShareLink).filter(
                FileShareLink.lookup_id == lookup_id,
                FileShareLink.revoked_at.is_(None),
            ).first()
            if not link:
                _reject()

            if not passwordmanger.Check(link.token_hash, secret):
                _reject()

            if link.expires_at is not None and link.expires_at <= datetime.datetime.now():
                _reject()

            if link.password_hash is not None:
                if not password or not passwordmanger.Check(link.password_hash, password):
                    _reject()

            db_file = db.query(Files).filter(
                Files.id == link.file_id, Files.deleted_at.is_(None)).first()
            if not db_file:
                _reject()
            # A link csak addig él, amíg a létrehozója ma is kiadhatná (pl. nem lépett ki azóta a csoportból).
            if not access_control.can_own_public_link(db, db_file, link.created_by_user_id):
                _reject()
            _mime_type = db_file.mime_type
            _filename = db_file.original_name
            link.access_count += 1
            link.last_accessed_at = datetime.datetime.now()
            file_id = db_file.id
            owner_id = db_file.owner_id
            object_key = ObjectStorageClient.build_object_key(
                db_file.scope, db_file.owner_id, db_file.id, db_file.group_id)
            permission = link.permission
            link_id = link.id
            db.commit()

        audit.record_failure(AuditAction.SHARE_LINK_ACCESSED, outcome="success", actor_type="anonymous",
                             target_type="share_link", target_id=link_id)

        # user_id NOT NULL a modellen, a hozzáférés viszont hitelesítés nélküli -
        # a fájl tulajdonosát rögzítjük "aktorként", a valódi (anonim) forrást
        # a metadata jelzi, hogy az audit log ne állítson valótlant.
        self.audit.log_action(
            file_id=file_id, user_id=owner_id, action="share_link_access", ip_address=ip,
            metadata={"actor": "anonymous", "link_id": str(link_id)},
        )

        return self.storage.presigned_get_url(
            object_key=object_key,
            expires_in=REDEEM_URL_TTL,
            force_attachment=(permission == "download"),
            mime_type=_mime_type,
            filename=_filename
        )
