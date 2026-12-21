from models import user_model, push_tokens_model, oauth_access_tokens_model
from schemas.IN import push
from services.auth.token.access import accesscheck
from db.session import SessionLocal
from services.auth.token.access import accessjti
import datetime
from core import config, InvalidTokenError, UserNotFoundError, UserIsInactive, logger
import re


class PushRegister():
    """
    Handles push notification token registration for mobile devices.

    This class validates OAuth access tokens, validates push token formats (Expo push tokens),
    and registers push notification tokens in the database for authenticated users.

    Attributes:
        push (push.RegisterTokenRequest): The push token registration request containing
            Bearer token, push token, device type, and device name.
        Bearer (str): The OAuth Bearer token for authentication.
        ip (str): The IP address of the client making the request.
        user_access (bool): Whether the user has valid access (set to True if token is valid).
        jti (str): The JWT ID extracted from the access token.
        user_id (str): The UUID of the authenticated user.
        token (str): The validated push notification token.
        device_type (str): The type of device (e.g., 'ios', 'android').
        device_name (str): The name/identifier of the device.

    Methods:
        __call__: Registers the push token in the database for the authenticated user.

    Raises:
        InvalidTokenError: If the access token is invalid, expired, or the push token format is invalid.
        UserNotFoundError: If the user associated with the access token is not found.
        UserIsInactive: If the user account is inactive.
    """

    def __init__(self, ip: str, push: push.RegisterTokenRequest):
        self.push = push
        self.Bearer = self.push.Bearer
        self.ip = ip
        if self.Bearer:
            if self.__checktoken(self.Bearer):
                self.user_access: bool = True
                self.jti = accessjti.AccessTokenJTI(self.ip, self.Bearer)
                self.user_id = self.__user_id()
                if self.__pushtokenvalidator:
                    self.token = self.push.token
                    self.device_type = self.push.device_type
                    self.device_name = self.push.device_name

    def __call__(self):
        with SessionLocal() as Session:
            new_data = push_tokens_model.PushTokens(
                user_id=self.user_id,
                token=self.token,
                device_type=self.device_type,
                device_name=self.device_name)
            db_user = Session.query(
                user_model.User).filter(
                user_model.User.id == self.user_id).first()
            if db_user:
                if db_user.is_active:
                    Session.add(new_data)
                    Session.commit()
                    logger.info(self.ip, {"user_id": str(db_user.id)}, "Új push token regisztrálva.")
                    return {"message": "Sikeres push token regisztráció.", "status_code": 200}
                elif not db_user.is_active:
                    raise UserIsInactive(message="Inaktív felhasználó push token regisztrációja.", extra={}, ip=self.ip)
            else:
                # SECURITY FIX: VULN-005
                raise UserNotFoundError(message="A felhasználó nem található a push token regisztrációnál.", extra={}, ip=self.ip)

    def __user_id(self):
        with SessionLocal() as Session:
            db_access_token = Session.query(
                oauth_access_tokens_model.OAuthAccessToken).filter(
                oauth_access_tokens_model.OAuthAccessToken.token == self.jti).first()
            if db_access_token:
                if db_access_token.expires_at > datetime.datetime.now(config.Timezone_OBJ):
                    return db_access_token.user_id
                else:
                    # SECURITY FIX: VULN-005
                    raise InvalidTokenError(
                        message="A hozzáférési token lejárt.", extra={}, ip=self.ip)
            else:
                # SECURITY FIX: VULN-005
                raise InvalidTokenError(
                    message="A hozzáférési token nem található.", extra={}, ip=self.ip)

    def __pushtokenvalidator(self):
        if type(self.push.token) is str:
            if re.fullmatch(r".+", self.push.token):
                if re.match(rf"^{re.escape("ExpoPushToken[")}", self.push.token) or re.match(
                        rf"^{re.escape("ExponentPushToken[")}", self.push.token) and re.search(r"]$", self.push.token):
                    return True
                else:
                    # SECURITY FIX: VULN-005
                    raise InvalidTokenError(
                        message="Érvénytelen push token formátum.", extra={}, ip=self.ip)

            else:
                # SECURITY FIX: VULN-005
                raise InvalidTokenError(
                    message="A push token nem lehet üres.", extra={}, ip=self.ip)

    def __checktoken(self, token: str):
        return accesscheck.AccessTokenCheck(self.ip, token)
