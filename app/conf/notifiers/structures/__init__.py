from conf.notifiers.structures.auth.login import LoginNotifier
from conf.notifiers.structures.auth.register import RegisterNotifier
from conf.notifiers.structures.auth.newdevice import NewDevice
from conf.notifiers.structures.auth.email_mfa import EmailMFA
from conf.notifiers.structures.auth.email_verify import EmailVerify
from conf.notifiers.structures.auth.forget_password import ForgetPasswordNotifier
from conf.notifiers.structures.auth.reset_password import ResetPassword
from conf.notifiers.structures.auth.already_registered import AlreadyRegisteredNotifier
from conf.notifiers.structures.auth.admin_register import AdminRegisterNotifier
from conf.notifiers.structures.group.createaddusertogroup import CreateAddUserToGroup
__all__ = ["LoginNotifier","RegisterNotifier","NewDevice","EmailMFA","EmailVerify","ForgetPasswordNotifier","ResetPassword", "AlreadyRegisteredNotifier", "AdminRegisterNotifier", "CreateAddUserToGroup","AdminRegisterNotifier"]
MessageOfType = [LoginNotifier,RegisterNotifier,NewDevice,EmailMFA,EmailVerify,ForgetPasswordNotifier,ResetPassword, AlreadyRegisteredNotifier, AdminRegisterNotifier, CreateAddUserToGroup]
