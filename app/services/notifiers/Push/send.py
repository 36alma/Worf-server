import json
import asyncio
from uuid import UUID
import requests
from core import RecordNotFoundError
from db.session import SessionLocal
from core import config, logger, PushSendError
from typing import Dict, Any, List
from models import push_tokens_model, notification_logs_model
import uuid6
from schemas.JSON import DataJson
from conf.notifiers.structures.base import BaseNotifier
from jinja2 import Environment, FileSystemLoader, select_autoescape


class PushSend():
    """
    Expo push értesítéseket küldő szolgáltatás.

    Betölti a push sablon JSON fájlt, `DataJson` szerint validálja, összegyűjti
    a címzettek aktív tokeneit, a sablont a `BaseNotifier` adatával rendereli,
    majd elküldi az Expo API-nak. Minden próbálkozás bekerül a
    `NotificationLogs` táblába.

    Attribútumok:
        user_id: Címzettek, akiknek az aktív tokenjeit használjuk.
        root: A JSON push sablon könyvtára.
        filename: A sablonfájl neve (`root` alatt).
        message_obj: Konkrét `BaseNotifier` a sablon elérésével és adattal.
        push_id: Egyedi azonosító az aktuális batch-hez.
        message: Renderelt és küldésre kész payload.
    """

    def __init__(self, user_id: List[UUID], root: str, filename: str, message_obj: BaseNotifier):
        """
        Inicializálja a PushSend szolgáltatást a felhasználókkal és a sablon
        elérésével.

        Args:
            user_id: Felhasználó-azonosítók listája, akiknek push üzenetet küldünk.
            root: Könyvtár, ahol a push értesítés JSON-ja található.
            filename: A JSON fájl neve.
            message_obj: `BaseNotifier` példány, amely a Jinja2 rendereléshez
                szükséges útvonalakat és adatot adja.

        A konstruktor lépései:
        - Egyedi push_id generálása az aktuális batch-hez
        - A JSON értesítés beolvasása és parszolása
        - Validálás `DataJson` sémával
        - Aktív push tokenek lekérdezése minden címzetthez
        - Üzenet-payload összeállítása (később kerül renderelésre)

        Hibák:
            FileNotFoundError: Ha a JSON fájl nem található.
            json.JSONDecodeError: Ha a JSON formátum hibás.
            ValidationError: Ha a JSON nem felel meg a `DataJson` sémának.
        """
        self.user_id = user_id
        self.root = root
        self.filename = filename
        self.message_obj = message_obj
        self.push_id = uuid6.uuid7()
        self.__jsontodict()
        self.datajson = DataJson(**self.json)
        self.__getuserspushtoken()
        self.__createmessage()

    async def __call__(self):
        """
        Hívhatóvá teszi az osztályt, és háttérszálon küld push értesítést.

        Returns:
            dict: Expo API válasz a státuszokkal és ticket ID-kkel.

        Raises:
            PushSendError: Ha az Expo API hívása hibára fut.
        """
        return await asyncio.to_thread(self.__send)

    def __jsontodict(self):
        """
        Beolvassa és dict-re alakítja a push értesítés JSON fájlt.

        Raises:
            FileNotFoundError: Ha a fájl nem található.
            json.JSONDecodeError: Ha a JSON érvénytelen.
        """
        with open(f"{self.root}/{self.filename}", "r", encoding="utf-8") as file:
            self.json = json.load(file)

    def __getuserspushtoken(self):
        """
        Összegyűjti a megadott felhasználók aktív push tokenjeit és naplóz.

        Lépések:
        1. Tokenek lekérdezése a felhasználónkénti táblából
        2. Csak az aktív (`is_active is True`) tokenek gyűjtése
        3. Minden küldési próbálkozás felvétele a `NotificationLogs` táblába

        Az aktív tokenek `self.users_token`-ben lesznek. Ha egy felhasználónak
        sincs aktív tokenje, warning kerül a logba; az inaktív tokenek csak
        debug szinten jelennek meg.
        """
        users_token: List[str] = []
        tokens_to_log: List[tuple[UUID, str]] = []
        for user_id in self.user_id:
            with SessionLocal() as Session:
                user_token = Session.query(
                    push_tokens_model.PushTokens).filter(
                    push_tokens_model.PushTokens.user_id == user_id)
                if user_token:
                    for i in user_token:
                        if i.is_active:
                            users_token.append(i.token)
                            tokens_to_log.append((user_id, i.token))
                        else:
                            logger.debug(
                                True, {"user_id": str(user_id)}, "Inactive push token skipped")
        if tokens_to_log:
            with SessionLocal() as session:
                for user_id, token in tokens_to_log:
                    session.add(
                        notification_logs_model.NotificationLogs(
                            user_id=user_id,
                            push_id=self.push_id,
                            token=token,
                            title=self.datajson.title,
                            body=self.datajson.body,
                            data=self.datajson.data,
                            status=notification_logs_model.Status_Type.Send,
                        )
                    )
                session.commit()
            logged_user_ids = sorted({str(uid) for uid, _ in tokens_to_log})
            logger.info(True, {"user_count": len(logged_user_ids)}, "Push notification logged")
        else:
            logger.warning(
                True, {"user_count": len(self.user_id), "user_ids": [str(uid) for uid in self.user_id]}, "No active push tokens found for users")
        self.users_token = users_token

    def __createmessage(self):
        """
        Összeállítja az Expo API által elvárt üzenet-payloadot.

        Tartalom:
        - to: push tokenek listája
        - title: értesítés címe
        - body: értesítés szövege
        - data: extra adat (None esetén üres dict)
        - sound: lejátszandó hang
        - priority: értesítés prioritása

        Az eredmény `self.message`-be kerül, amelyet küldés előtt
        Jinja2-vel renderelünk a notifier adataival.
        """
        self.message: Dict[str, Any] = {
            "to": self.users_token,
            "title": self.datajson.title,
            "body": self.datajson.body,
            "data": self.datajson.data or {},
            "sound": self.datajson.sound,
            "priority": self.datajson.priority,
        }

    def __send(self):
        """
        Push értesítés küldése az Expo API felé.

        A payloadot először Jinja2-vel rendereljük a notifier sablonjával és
        adatával, majd POST kérésben elküldjük az Expo push végpontra. Ha van
        `EXPO_ACCESS_TOKEN`, Bearer token kerül a headerbe.

        Returns:
            dict: Expo API válasz státuszokkal és ticket ID-kkel.

        Raises:
            PushSendError: HTTP hiba, timeout vagy nem 2xx válasz esetén; az
                üzenet tartalmazza a `push_id`-t is.

        Note:
            A timeout 15 másodperc. Az EXPO_ACCESS_TOKEN megléte esetén
            Authorization header is készül.
        """
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if config.EXPO_ACCESS_TOKEN:
            headers["Authorization"] = f"Bearer {config.EXPO_ACCESS_TOKEN}"
        try:
            self.__replace_data()
            r = requests.post(config.EXPO_PUSH_URL, json=self.message, headers=headers, timeout=15)
            r.raise_for_status()
            payload = r.json()
        except requests.RequestException as e:
            raise PushSendError(message="Push küldés sikertelen.", extra={"push_id": str(self.push_id), "error_type": type(e).__name__, "error_message": str(e)})
        return payload

    def __replace_data(self):
        """
        Rendereli a sablon alapú mezőket küldés előtt.

        A notifier `push_template_root` és `push_template_file` mezőiből tölti
        be a Jinja2 sablont, majd a `message_obj.data` adataival rendereli. A
        renderelt érték kerül a title, body és data mezőkbe; ha a `data` mezőbe
        strukturált adat kell, a sablon adjon vissza JSON szöveget.
        """
        if self.message_obj.push_template_root is not None and self.message_obj.push_template_file is not None:
            env = Environment(loader=FileSystemLoader(
                f"{self.message_obj.push_template_root}"), autoescape=select_autoescape(["html", "xml"]))
            template = env.get_template(self.message_obj.push_template_file)
            self.message["body"] = template.render(**self.message_obj.data)
            self.message["title"] = template.render(**self.message_obj.data)
            self.message["data"] = template.render(**self.message_obj.data)
        else:
            raise RecordNotFoundError(
                message="A push sablonfájl nem található.",
                extra={"push_id": str(self.push_id),
                       "template_root": self.message_obj.push_template_root,
                       "template_file": self.message_obj.push_template_file})
