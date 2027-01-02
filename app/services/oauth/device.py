"""A saját alkalmazás OAuth belépése: eszközrögzítés és belépési értesítések (a natív login megfelelője).

A szerver OAuth oldalai süti nélküliek, ezért az eszközt a `/oauth/token` kérésben küldött
`device_token` azonosítja, amit az alkalmazás őriz meg.
"""
import asyncio
import datetime
import hashlib
import threading
from dataclasses import dataclass
from uuid import UUID

import uuid6

from conf.notifiers.structures import LoginNotifier, NewDevice
from conf.notifiers.structures.base import BaseNotifier
from core import config, logger
from db.session import SessionLocal
from models import devices_model, user_model
from services.notifiers.Main.notifiers import Notifiers


@dataclass(frozen=True)
class DeviceInfo:
    type: str
    name: str | None
    token: str | None
    safe: bool


@dataclass(frozen=True)
class Registered:
    device_id: UUID
    new: bool
    token: str | None  # csak új, megbízhatónak jelölt eszköznél; ekkor látszik egyedül


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def register(user_id: UUID, info: DeviceInfo) -> Registered:
    """Ismert eszköz frissítése, vagy új eszköz felvétele."""
    Devices = devices_model.Devices
    now = datetime.datetime.now(config.Timezone_OBJ)
    with SessionLocal() as db:
        device = None
        if info.token:
            device = db.query(Devices).filter(
                Devices.name == _hash(info.token), Devices.user_id == user_id).first()
        if device is not None:
            device.last_authentication = now
            if info.name:
                device.label = info.name
            device_id = device.id
            db.commit()
            return Registered(device_id=device_id, new=False, token=None)
        raw = str(uuid6.uuid7())
        device = Devices(name=_hash(raw), type=info.type, label=info.name, safe_device=info.safe,
                         ip_address=None,  # GDPR: nyílt IP-t nem tárolunk
                         last_authentication=now, user_id=user_id)
        db.add(device)
        db.flush()
        device_id = device.id
        db.commit()
    return Registered(device_id=device_id, new=True, token=raw if info.safe else None)


def touch(device_id: UUID | None) -> None:
    """A munkamenet frissítése is használat: a takarítás az utolsó belépés ideje alapján töröl."""
    if device_id is None:
        return
    Devices = devices_model.Devices
    with SessionLocal() as db:
        db.query(Devices).filter(Devices.id == device_id).update(
            {Devices.last_authentication: datetime.datetime.now(config.Timezone_OBJ)}, synchronize_session=False)
        db.commit()


def _send(ip: str, user_id: UUID, device_type: str, new_device: bool, access_token: str) -> None:
    with SessionLocal() as db:
        row = db.query(user_model.User.full_name, user_model.User.username).filter(
            user_model.User.id == user_id).first()
    if row is None:
        return
    name = str(row[0] or row[1])
    now = datetime.datetime.now(config.Timezone_OBJ).strftime("%Y-%m-%d %H:%M:%S")
    messages: list[BaseNotifier] = [LoginNotifier(recipients_id=user_id, username=name, ip=ip, device=device_type, date=now)]
    if new_device:
        messages.insert(0, NewDevice(receiver_user_id=user_id, ip=ip, device_type=device_type, fullname=name))
    channels = ["mail", "push", "telegram"] if config.MAIL_ENABLED is True else ["push", "telegram"]
    for message in messages:
        try:
            asyncio.run(Notifiers(ip=ip, types=channels, message_obj=message, access_token=access_token)())
        except Exception as exc:  # noqa: BLE001 - egy értesítés hibája nem állíthatja meg a többit
            logger.error(ip, {"event": "LoginNoticeFailed", "error_type": type(exc).__name__},
                         "A belépési értesítés nem küldhető el.")


def notify(ip: str, user_id: UUID, device_type: str, new_device: bool, access_token: str) -> None:
    """Belépési (és új eszköznél eszköz-) értesítés háttérszálon; a belépést nem akaszthatja meg."""
    threading.Thread(target=_send, args=(ip, user_id, device_type, new_device, access_token), daemon=True).start()
