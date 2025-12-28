from jinja2 import Environment, FileSystemLoader
from core import config,logger,MissingPrerequisites
from conf.notifiers.structures.auth.email_verify import EmailVerify
import pathlib
class EmailSend():
    def __init__(self,ip:str,user_id:str,message_obj:EmailVerify):
        self.ip = ip
        self.user_id = user_id
        self.message_obj = message_obj

    def __call__(self):
       if self.__checkpath(root=self.message_obj.mail_template_root,filename=self.message_obj.mail_template_file):
           
        else:
            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Email cím megerősítése nem sikerült.")
    def __checkpath(self,root:str|None,filename:str|None):
        if root != None and filename != None and root != "" and filename != "":
            file_path = pathlib.Path(root) / filename
            if file_path.exists():
                return True
            else:
                raise MailSendError(message=f"(USER_ID:{self.user_id}) Mail sablonfájl nem érhető el. {root}/{filename}",ip=self.ip)
    
            
    def __loadtemplate(self):
        if self.message_obj.mail_template_root != None and self.message_obj.mail_template_file != None:
            if self.__checkpath(root=self.message_obj.mail_template_root, filename=self.message_obj.mail_template_file):
                env = Environment(loader=FileSystemLoader(self.message_obj.mail_template_root))
                template = env.get_template(self.message_obj.mail_template_file)
                self.rendered_html = template.render(**self.message_obj.data)
        else:
            raise MissingPrerequisites(ip=self.ip,message=f"(USER_ID:{self.user_id}) Email cím megerősítése nem sikerült.")
