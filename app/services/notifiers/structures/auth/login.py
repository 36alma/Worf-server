import services.notifiers.structures.base as BASE

class LoginNotifier(BASE.BaseNotifier):
    Type = "LOGIN"
    telegram_template_root = "templates/notifiers/TELEGRAM/AUTH/login"
    telegram_template_file = "login.json"
    mail_template_root = "templates/notifiers/MAIL/AUTH/login"
    mail_template_file = "login.html"
    description = "Login notification"
    username:str
    ip:str
    device:str
    location:str
    date:str