"""Egy fájl tárhely-objektumainak törlése: az eredeti és a belőle készült képek."""
import uuid

from core import logger
from models.files.files import Files
from services.files.image_service import ImageProcessingService
from services.files.main import ObjectStorageClient


def _delete_keys(storage: ObjectStorageClient, keys: list[str], ip: str | bool) -> None:
    """Kulcsonként töröl: egy hiba nem akasztja meg a többit, sem a hívó DB-törlését."""
    for key in keys:
        try:
            storage.delete_object(key)
        except Exception as exc:
            logger.error(
                ip, {"error_type": type(exc).__name__, "object_key": key, "error_message": str(exc)},
                "Failed to delete object from storage")


def _derived_keys(file_id: uuid.UUID) -> list[str]:
    return [ImageProcessingService.derived_object_key(file_id, kind) for kind in ("thumb", "preview")]


def delete_derived_objects(storage: ObjectStorageClient, file_id: uuid.UUID, ip: str | bool) -> None:
    _delete_keys(storage, _derived_keys(file_id), ip)


def delete_file_objects(storage: ObjectStorageClient, db_file: Files, ip: str | bool) -> None:
    keys = [ObjectStorageClient.build_object_key(
        db_file.scope, db_file.owner_id, db_file.id, db_file.group_id)]
    # A státusz dönt, nem a tárolt útvonal: félbemaradt generálásnál ('failed') a thumbnail
    # már fent lehet úgy, hogy az útvonala nem került be a sorba.
    if db_file.thumbnail_status != "none":
        keys += _derived_keys(db_file.id)
    _delete_keys(storage, keys, ip)
