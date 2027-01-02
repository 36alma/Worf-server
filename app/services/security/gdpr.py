"""Érintetti kérelmek az appból (audit terv 9.3). Az export az `audit-admin` konténerben készül."""
from core import ValidationError, config
from services.audit import writer as audit
from services.audit.actions import AuditAction
from services.security import sessions


def request_export(ip: str, bearer: str) -> None:
    """A kérés audit eseményként rögzül; az ellenőrző erről riaszt, az admin a webfelületen látja."""
    user_id = sessions.current_session(ip, bearer).user_id
    if not config.AUDIT_ENABLED:
        message = f"Az adatexport az alkalmazásból most nem kérhető. Írj ide: {config.SUPPORT_MAIL}"
        raise ValidationError(ip=ip, extra={}, message=message, client_message=message)
    audit.record_now(AuditAction.GDPR_EXPORT_REQUESTED, actor=user_id, target=user_id)
