from services.notifiers.structures.base import BaseNotifier

class RegisterNotifier(BaseNotifier):
    Type = "REGISTER"
    Broadcast_notification = False
    mail_template_root = "templates/notifiers/MAIL/register"
    mail_template_file = "register.html"
    description = "Register notification"
    