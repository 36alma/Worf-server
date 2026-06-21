from db.session import SessionLocal
from core import logger, InvalidTokenError, config
from models import push_tokens_model
import re
import datetime


class PushDeactive:
    """
    Handles push notification token deactivation for mobile devices.

    This class validates push token formats (Expo push tokens) and deactivates
    push notification tokens in the database by setting their is_active flag to False.

    Attributes:
        ip (str): The IP address of the client making the request.
        user_id (str): The UUID of the user requesting deactivation.
        push_token (str): The push notification token to deactivate.
        valid (bool): Whether the push token format is valid (set during initialization).

    Methods:
        __call__(): Executes the deactivation process and returns the result.

    Raises:
        InvalidTokenError: If the push token format is invalid, empty, or not found in the database.

    Returns:
        dict: A dictionary with status code and message indicating success or current state:\n
            - {"code": 200, "message": "Push token deaktiválva."} if successfully deactivated
            - {"code": 200, "message": "Push token már inaktív."} if already inactive
    """

    def __init__(self, ip: str, user_id: str, push_token: str) -> None:
        self.ip = ip
        self.user_id = user_id
        self.push_token = push_token
        self.valid = self.__pushtokenvalidator()

    def __call__(self) -> dict["str", str | int] | None:
        if self.valid:
            db = self.__removedb()
            if db == True:
                return {"code": 200, "message": "Push token deaktiválva."}
            elif db == False:
                return {"code": 200, "message": "Push token már inaktív."}
        return None

    def __removedb(self) -> bool:
        with SessionLocal() as Session:
            db_token = (
                Session.query(push_tokens_model.PushTokens)
                .filter(push_tokens_model.PushTokens.token == self.push_token)
                .first()
            )
            if db_token:
                if db_token.is_active is True:
                    db_token.is_active = False
                    db_token.update_at = datetime.datetime.now(
                        config.Timezone_OBJ
                    )
                    Session.commit()
                    logger.Log(
                        ip=self.ip, e=f"(PUSH_TOKEN_ID:{db_token.id}) Push token deaktiválva."
                    )
                    return True
                logger.debug(
                    ip=self.ip, e=f"(PUSH_TOKEN_ID:{db_token.id}) Push token már inaktív."
                )
                return False
            raise InvalidTokenError(
                ip=self.ip, message=f"(PUSH_TOKEN:{self.push_token}) Push token nem található."
            )

    def __pushtokenvalidator(self) -> bool:
        if self.push_token:
            if re.fullmatch(r"Expo(nent)?PushToken\[[^\]]+\]", self.push_token):
                return True
            raise InvalidTokenError(
                message=f"(USER_ID:{
                    self.user_id}) (PUSH_TOKEN:{
                    self.push_token}) Érvénytelen push token formátum.",
                ip=self.ip,
            )
        raise InvalidTokenError(
            message=f"(USER_ID:{
                self.user_id}) (PUSH_TOKEN:{
                self.push_token}) A push token nem lehet üres.",
            ip=self.ip,
        )
