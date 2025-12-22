from conf.notifiers.structures.auth.login import LoginNotifier
from conf.notifiers.structures.auth.register import RegisterNotifier
from conf.notifiers.structures.auth.newdevice import NewDevice
__all__ = ["LoginNotifier","RegisterNotifier","NewDevice"]
MessageOfType = [LoginNotifier,RegisterNotifier,NewDevice]