"""Mit kell visszavenni attól, aki kikerül egy csoportból.

A csoport tartalmához a hozzáférést minden kéréskor a tagság dönti el. Itt csak az kerül, ami a tagságtól független
sorként maradna életben: a neki szóló közvetlen megosztások, az általa létrehozott nyilvános linkek és a neki kiadott,
még fel nem használt szavazótokenek. A linkeknél az is számít, ha a fájl nem a csoporté, csak meg volt vele osztva,
és a kilépő a tagsága révén adhatta ki. A hívó tranzakciójában fut, hogy a tagsággal együtt vagy egyik se törlődjön."""
import datetime
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session as OrmSession

from models.files.file_share_links import FileShareLink
from models.files.files import Files
from models.files.files_shares import FileSharesModel
from models.files.folder_shares import FolderSharesModel
from models.files.folders import Folders
from models.poll.poll import Poll
from models.vote.vote_token import VoteToken
from services.files import access_control


def _revoke_links(Session: OrmSession, user_id: UUID) -> None:
    """Visszavonja a felhasználó minden élő nyilvános linkjét, amelyet a jelenlegi jogaival már nem adhatna ki."""
    links = Session.execute(
        select(FileShareLink, Files).join(Files, Files.id == FileShareLink.file_id).where(
            FileShareLink.created_by_user_id == user_id, FileShareLink.revoked_at.is_(None))).all()
    for link, file in links:
        if not access_control.can_own_public_link(Session, file, user_id):
            link.revoked_at = datetime.datetime.now()


def RevokeLeaverAccess(Session: OrmSession, group_id: UUID, user_id: UUID) -> None:
    # A tagság törlésének már látszania kell, mert a linkek sorsát a megmaradt jogok döntik el.
    Session.flush()
    group_files = select(Files.id).where(Files.scope == "group", Files.group_id == group_id)
    group_folders = select(Folders.id).where(Folders.scope == "group", Folders.group_id == group_id)
    Session.execute(delete(FileSharesModel).where(
        FileSharesModel.shared_with_user_id == user_id, FileSharesModel.file_id.in_(group_files)))
    Session.execute(delete(FolderSharesModel).where(
        FolderSharesModel.shared_with_user_id == user_id, FolderSharesModel.folder_id.in_(group_folders)))
    _revoke_links(Session, user_id)
    Session.execute(update(VoteToken).where(
        VoteToken.user_id == user_id, VoteToken.used_at.is_(None), VoteToken.revoked_at.is_(None),
        VoteToken.poll_id.in_(select(Poll.id).where(Poll.group_id == group_id)),
    ).values(revoked_at=datetime.datetime.now(datetime.timezone.utc)))
