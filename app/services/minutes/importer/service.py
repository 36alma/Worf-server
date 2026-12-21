from uuid import UUID

from core import FeatureDisabledError, RecordNotFoundError, config
from db.session import SessionLocal
from models.files.files import Files
from schemas.JSON.minutes.import_proposal import MeetingMinutesProposal
from services.files.main import ObjectStorageClient
from services.minutes.importer.ai_structure import StructureMinutesFromText
from services.minutes.importer.extract import extract_document


class MinutesImportService:
    @staticmethod
    def analyze(ip: str, group_id: UUID, file_id: UUID) -> MeetingMinutesProposal:
        if not config.MINUTES_AI_IMPORT_ENABLED:
            raise FeatureDisabledError(
                ip=ip, message="A jegyzőkönyv-import (AI mezőkinyerés) funkció nincs engedélyezve.", extra={})

        with SessionLocal() as Session:
            db_file = Session.query(Files).filter(
                Files.id == file_id, Files.deleted_at.is_(None)).first()
            if db_file is None:
                raise RecordNotFoundError(ip=ip, message="A fájl nem található.", extra={"file_id": str(file_id)})
            if db_file.group_id != group_id:
                raise RecordNotFoundError(
                    ip=ip, message="A fájl nem ebbe a csoportba tartozik.", extra={"file_id": str(file_id), "group_id": str(group_id)})
            scope = db_file.scope
            owner_id = db_file.owner_id
            file_group_id = db_file.group_id
            mime_type = db_file.mime_type

        object_key = ObjectStorageClient.build_object_key(scope, owner_id, file_id, file_group_id)
        file_bytes = ObjectStorageClient().download_bytes(object_key)

        extracted = extract_document(ip=ip, file_bytes=file_bytes, mime_type=mime_type)
        proposal = StructureMinutesFromText(ip=ip, raw_text=extracted.raw_text)
        if extracted.warnings:
            existing_notes = proposal.confidence_notes or ""
            proposal.confidence_notes = "\n".join([existing_notes, *extracted.warnings]).strip()
        return proposal
