import services.notifiers.structures.base as BASE

class RegisterNotifier(BASE.BaseNotifier):
    Type = "REGISTER"
    mail_template_root = "templates/notifiers/MAIL/register"
    mail_template_file = "register.html"
    description = "Register notification"
    