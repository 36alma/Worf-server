import services.notifiers.structures.base as BASE

class LoginNotifier(BASE.BaseNotifier):
    Type = "LOGIN"
    Broadcast_notification = False
    telegram_mode= True
    telegram_template_root = "templates/notifiers/TELEGRAM/AUTH/login"
    telegram_template_file = "login.json"
    mail_mode = True
    mail_template_root = "templates/notifiers/MAIL/AUTH/login"
    mail_template_file = "login.html"
    mail_subject = "Új belépés"
    push_mode = True
    push_template_root = ""
    push_template_file = ""
    description = "Login notification" 

    username:str
    ip:str
    device:str
    location:str
    date:str
