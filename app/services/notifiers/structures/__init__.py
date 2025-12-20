from services.notifiers.structures.auth.login import LoginNotifier
from services.notifiers.structures.auth.register import RegisterNotifier
__all__ = ["LoginNotifier","RegisterNotifier"]
MessageOfType = [LoginNotifier,RegisterNotifier]