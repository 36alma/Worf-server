from services.notifiers.structures.base import BaseNotifier

class LoginNotifier(BaseNotifier):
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

    def __init__(self,username:str,ip:str,device:str,date:str)
        self.username = username
        self.ip = ip
        self.device = device
        self.date = date
