from services.audit import writer as audit
from services.audit.actions import AuditAction
import threading
import datetime
from core import logger
from core.config import config
from db.session import SessionLocal
from models.files.files import Files
from services.files.main import ObjectStorageClient
from services.files.object_cleanup import delete_file_objects
from services.files.upload_service import FileUploadService
from services.minutes.utils.delete.purge import PurgeExpiredMeetingMinutes
from services.notifiers.inbox.purge import PurgeExpiredInboxItems
from services.post.post import PostServices
from services.security.purge import (
    purge_expired_activity_logs, purge_expired_email_reverts, purge_expired_protection_records,
    purge_expired_sessions)
from services.post.utils.delete.purge import PurgeExpiredPosts
from services.oauth.client_admin import purge_stale_unused_clients


class PostPublishScheduler:
    """Percenként publikálja a lejárt `publish_at`-ú (`scheduled`), és archiválja a lejárt `expires_at`-ú bejegyzéseket."""

    def __init__(self, interval: int = 60):
        self.interval = interval
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        logger.info(True, {}, "PostPublishScheduler started")

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=10)
        logger.info(True, {}, "PostPublishScheduler stopped")

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                published = PostServices.publish_due_posts()
                if published:
                    logger.info(True, {}, f"PostPublishScheduler: {published} időzített bejegyzés publikálva")
            except Exception as e:
                logger.error(True, {"error_type": type(e).__name__, "error_message": str(e)}, "PostPublishScheduler error")
            try:
                PostServices.archive_expired_posts()
            except Exception as e:
                logger.error(True, {"error_type": type(e).__name__, "error_message": str(e)}, "PostPublishScheduler archive error")
            self._stop_event.wait(self.interval)


class ThumbnailRetryScheduler:
    """Időnként újrapróbálja a sikertelen vagy félbemaradt thumbnail generálásokat."""

    def __init__(self, interval: int = 300):
        self.interval = interval
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        logger.info(True, {}, "ThumbnailRetryScheduler started")

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=10)
        logger.info(True, {}, "ThumbnailRetryScheduler stopped")

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                retried = FileUploadService().retry_thumbnails()
                if retried:
                    logger.info(True, {}, f"ThumbnailRetryScheduler: {retried} thumbnail generálás újrapróbálva")
            except Exception as e:
                logger.error(True, {"error_type": type(e).__name__, "error_message": str(e)}, "ThumbnailRetryScheduler error")
            self._stop_event.wait(self.interval)


class CleanupScheduler:
    def __init__(self, interval: int = 21600):
        self.interval = interval
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()
        self.storage = ObjectStorageClient()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        logger.info(True, {}, "CleanupScheduler started")

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=10)
        logger.info(True, {}, "CleanupScheduler stopped")

    def _run(self) -> None:
        tasks = (
            ("", self._cleanup_expired_files),
            ("OAuth DCR cleanup ", self._cleanup_stale_dcr_clients),
            ("minutes trash cleanup ", self._cleanup_expired_minutes),
            ("post trash cleanup ", self._cleanup_expired_posts),
            ("inbox cleanup ", self._cleanup_expired_inbox_items),
            ("login protection cleanup ", purge_expired_protection_records),
            ("session cleanup ", purge_expired_sessions),
            ("activity log cleanup ", purge_expired_activity_logs),
            ("email revert cleanup ", purge_expired_email_reverts),
        )
        while not self._stop_event.is_set():
            for label, task in tasks:
                try:
                    task()
                except Exception as e:
                    logger.error(True, {"error_type": type(e).__name__, "error_message": str(e)}, f"CleanupScheduler {label}error")
            self._stop_event.wait(self.interval)

    def _cleanup_expired_minutes(self) -> None:
        purged = PurgeExpiredMeetingMinutes(retention_days=config.MINUTES_TRASH_RETENTION_DAYS)
        if purged:
            logger.info(True, {}, f"CleanupScheduler: {purged} lejárt kukás jegyzőkönyv véglegesen törölve")

    def _cleanup_expired_posts(self) -> None:
        purged = PurgeExpiredPosts(retention_days=config.POST_TRASH_RETENTION_DAYS)
        if purged:
            logger.info(True, {}, f"CleanupScheduler: {purged} lejárt kukás bejegyzés véglegesen törölve")

    def _cleanup_expired_inbox_items(self) -> None:
        purged = PurgeExpiredInboxItems(
            retention_days=config.NOTIFICATION_INBOX_RETENTION_DAYS,
            trash_days=config.NOTIFICATION_INBOX_TRASH_DAYS)
        if purged:
            logger.info(True, {}, f"CleanupScheduler: {purged} lejárt vagy törölt inbox-elem véglegesen törölve")

    def _cleanup_stale_dcr_clients(self) -> None:
        if not config.OAUTH_ENABLED or not config.OAUTH_DCR_ENABLED:
            return
        revoked = purge_stale_unused_clients()
        if revoked:
            logger.info(True, {}, f"CleanupScheduler: {revoked} inaktív DCR OAuth kliens visszavonva")

    def _cleanup_expired_files(self) -> None:
        cutoff = datetime.datetime.now() - datetime.timedelta(days=config.CLEANUP_DAYS)
        with SessionLocal() as db:
            expired = db.query(Files).filter(
                Files.deleted_at.is_not(None),
                Files.deleted_at < cutoff,
            ).all()
            for f in expired:
                try:
                    delete_file_objects(self.storage, f, True)
                    audit.record_defensive(db, AuditAction.FILE_PURGED, actor_type="system",
                                           target_type="file", target_id=f.id)
                    db.delete(f)
                    logger.info(True, {}, "Cleaned up expired file")
                except Exception as e:
                    logger.error(True, {"error_type": type(e).__name__, "error_message": str(e)}, "Failed to clean up file")
            db.commit()
