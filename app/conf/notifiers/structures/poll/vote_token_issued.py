import datetime
from uuid import UUID

from conf.notifiers.structures.base import BaseNotifier
from core import config


class VoteTokenIssued(BaseNotifier):
    """Szavazó token kiadása egy tagnak. A nyers token szándékosan NEM kerül a példányba (sem a `data`
    sablon-kontextusba, sem a naplóba): a tokent csak az API adja vissza, az értesítés csak a kiadás tényét
    és a lejáratot közli."""
    Type = "VoteTokenIssued"
    category = "GROUP"
    user_configurable = True
    inbox_mode = True
    members_only = True
    required_group_permission = None
    Broadcast_notification = False
    telegram_mode = True
    telegram_template_root = "conf/templates/notifiers/TELEGRAM/POLL/votetokenissued"
    telegram_template_file = "votetokenissued.json"
    mail_mode = True
    mail_template_root = "conf/templates/notifiers/MAIL/POLL"
    mail_template_file = "votetokenissued.html"
    mail_subject = "Szavazó tokent kapott"
    push_mode = True
    push_template_root = "conf/templates/notifiers/PUSH/POLL"
    push_template_file = "votetokenissued.json"
    description = "Vote token issued to a group member for a poll"

    def __init__(self, receiver_user_id: UUID | list[UUID], question: str, group_name: str,
                 expires_at: datetime.datetime) -> None:
        self.question = question
        self.group_name = group_name
        self.expires_at = expires_at.astimezone(config.Timezone_OBJ).strftime("%Y-%m-%d %H:%M:%S")
        super().__init__(receiver_user_id)
