from enum import StrEnum


class MinutesErrorCode(StrEnum):
    """Stabil, géppel olvasható hibakódok a jegyzőkönyv-szabályok megsértésére.

    A `ValidationError` `client_message`-e ezt kapja, így a kliens a válasz
    `detail` mezőjéből meg tudja különböztetni az azonos státuszkódú hibákat
    (a részletes, magyar üzenet továbbra is csak a szerver naplójába kerül).
    """
    MINUTE_TAKER_REQUIRED = "minutes.minute_taker_required"
    MINUTE_TAKER_NOT_ELIGIBLE = "minutes.minute_taker_not_eligible"
    MINUTE_TAKER_IS_WITNESS = "minutes.minute_taker_is_witness"
    WITNESS_REQUIRED = "minutes.witness_required"
    WITNESS_REQUIRES_USER = "minutes.witness_requires_registered_user"
    WITNESS_NOT_ELIGIBLE = "minutes.witness_not_eligible"
    WITNESS_IS_MINUTE_TAKER = "minutes.witness_is_minute_taker"
    RECALL_INVALID_STATE = "minutes.recall_invalid_state"
    RESTORE_NOT_ARCHIVED = "minutes.restore_not_archived"
    RESTORE_VERSION_IN_PROGRESS = "minutes.restore_version_in_progress"
    ARCHIVE_INVALID_STATE = "minutes.archive_invalid_state"
    NOT_ARCHIVED = "minutes.not_archived"
    ARCHIVED_READ_ONLY = "minutes.archived_read_only"
    DELETE_INVALID_STATE = "minutes.delete_invalid_state"
    TRASH_RESTORE_EXPIRED = "minutes.trash_restore_expired"
    TAG_INVALID = "minutes.tag_invalid"
    TAG_LIMIT_REACHED = "minutes.tag_limit_reached"
