from schemas.IN import User,UserLogin,UserForgetPassword,UserResetPassword,UserMultiFactorAuthentication,UserTokenCreate,UserLogout,Bearer
from core import logger
from services.auth.register.register import Auth_Register_Class
from services.auth.login.login import Auth_Login_Class
from services.auth.forget_password.forget_password import Auth_Forget_Password_Class
from services.auth.reset_password.reset_password import Auth_Reset_Password_Class
from services.auth.MFA.main import MultiFactorAuthentication_Class
from services.auth.token import Token_Class
from services.auth.logout import Auth_Logout_Class
from services.auth.email_verify import EmailVerify_Class
from schemas.IN import UserVerifyEmail
from services.auth.email_verify.email_send import EmailSend_Class
from services.auth.auth_utils import GetUserIdFromJti,JWTTokenDecoded,SHACreate
from services.auth.reset_password import ResetPasswordTokenCheck
class Auth():
    """
    Auth szolgáltatás-facade az API réteg számára. Egyetlen példányon keresztül
    hívhatók a regisztráció, bejelentkezés, jelszó-visszaállítás, token frissítés,
    többfaktoros hitelesítés és kijelentkezés folyamatai.

    Használat:
        >>> auth = Auth()
        >>> auth.login_user(ip="203.0.113.10", user=UserLogin(email="foo@bar.hu", password="***", client_id="abc", client_secret="secret", device_type="browser", safe_device=True))

    Visszatérés:
        A metódustól függően dict üzenet/tokenpár vagy RedirectResponse (ha MFA átirányítás szükséges).

    Kivételek:
        A metódusok továbbdobhatják a domain hibákat, például AuthenticationError,
        UserNotFoundError, InvalidCredentialsError, InvalidTokenError, InvalidClientError,
        MissingPrerequisites, DatabaseError. Részletek a metódus docstringekben.
    """
    def __init__(self) -> None:
        """Inicializálja az Auth aggregátort; nincs mellékhatás."""
        logger.debug(True,"Auth services init")
    
    def create_user(self,ip:str,user:User): # pyright: ignore[reportUnusedFunction]
        """
        Új felhasználó regisztrációja.

        Paraméterek:
            ip: kliens IP címe.
            user: `schemas.IN.User` Pydantic modell a szükséges mezőkkel.

        Visszatérés:
            dict: siker esetén `{"message": "Felhasználó regisztrálva."}`; érvénytelen input esetén hibaüzenetet és opcionális `status_code` mezőt tartalmazó dict.

        Kivételek:
            AuthenticationError: ha a név, email vagy jelszópolitika ellenőrzése elbukik.

        Példa:
            >>> Auth().create_user(ip="203.0.113.10", user=user_payload)
        """
        return Auth_Register_Class(ip=ip,user=user)()
     
    def login_user(self,ip:str, user:UserLogin): # pyright: ignore[reportUnusedFunction]
        """
        Felhasználó bejelentkezése, opcionális 2FA átirányítással.

        Paraméterek:
            ip: kliens IP címe.
            user: `schemas.IN.UserLogin` modell (email, jelszó, kliens adatok).

        Visszatérés:
            dict: `{"access_token": "...", "refresh_token": "..."}` sikeres bejelentkezéskor.
            RedirectResponse: 303 átirányítás MFA endpointra, ha TOTP szükséges.

        Kivételek:
            AuthenticationError, UserNotFoundError, InvalidCredentialsError: hibás email/jelszó esetén.
            InvalidTokenError, InvalidClientError, RecordNotFoundError, DatabaseRecordError, MissingPrerequisites, AppError: a LoginHandel és token műveletek során.

        Példa:
            >>> Auth().login_user(ip="203.0.113.10", user=login_payload)
        """
        return Auth_Login_Class(ip=ip,user=user)()
        
    def forget_password(self,ip:str,user:UserForgetPassword): # pyright: ignore[reportUnusedFunction]
        """
        Jelszó-visszaállító email kérése.

        Paraméterek:
            ip: kliens IP címe.
            user: `schemas.IN.UserForgetPassword` modell (email).

        Visszatérés:
            dict: `{"message": "Jelszó visszaállító email küldve."}` siker esetén.

        Kivételek:
            AuthenticationError: érvénytelen email formátum vagy belső hiba.
            UserNotFoundError: ha az emailhez nem tartozik felhasználó.

        Példa:
            >>> Auth().forget_password(ip="203.0.113.10", user=forget_payload)
        """
        return Auth_Forget_Password_Class(ip=ip,user=user)()
        
    def reset_password(self,ip:str,user:UserResetPassword,reset_token:str): # pyright: ignore[reportUnusedFunction]
        """
        Jelszó visszaállítása reset token alapján.

        Paraméterek:
            ip: kliens IP címe.
            user: `schemas.IN.UserResetPassword` (új jelszó, megerősítés).
            reset_token: a kapott visszaállító token nyers értéke.

        Visszatérés:
            dict: `{"message": "Jelszó visszaállítva."}` vagy jelszópolitikai hiba esetén hibaüzenet + `errors` lista.

        Kivételek:
            AuthenticationError: token lejárt vagy jelszavak nem egyeznek.
            InvalidTokenError: érvénytelen vagy visszavont token.
            UserNotFoundError: ha a tokenhez tartozó felhasználó nem létezik.

        Példa:
            >>> Auth().reset_password(ip="203.0.113.10", user=reset_payload, reset_token="raw-token")
        """
        return Auth_Reset_Password_Class(ip=ip,user=user,reset_token=reset_token)()
    
    def token_create(self,ip:str,user:UserTokenCreate):
        """
        Új access/refresh token pár igénylése érvényes refresh tokennel.

        Paraméterek:
            ip: kliens IP címe.
            user: `schemas.IN.UserTokenCreate` modell (refresh_token, client_id, client_secret).

        Visszatérés:
            dict[str, str]: `{"access_token": "...", "refresh_token": "..."}` siker esetén.

        Kivételek:
            InvalidTokenError: ha a megadott refresh/access token lejárt, visszavont vagy nem található.

        Példa:
            >>> Auth().token_create(ip="203.0.113.10", user=token_payload)
        """
        return Token_Class(ip=ip,user=user)()
    
    def multi_factor_authentication(self,ip:str,user:UserMultiFactorAuthentication):
        """
        Többfaktoros hitelesítés (TOTP vagy email kód) végrehajtása és siker esetén login.

        Paraméterek:
            ip: kliens IP címe.
            user: `schemas.IN.UserMultiFactorAuthentication` modell.

        Visszatérés:
            dict: access/refresh token pár sikeres 2FA után.
            dict: `{"message": "Email kód küldve."}` ha email kód generálás történt.

        Kivételek:
            InvalidTokenError: érvénytelen vagy lejárt 2FA token.
            InvalidMultiFactorTypeError: nem támogatott 2FA típus.
            InvalidMultiFactorNumberError: hibás TOTP/email kód.
            InvalidClientError, RecordNotFoundError, DatabaseRecordError, MissingPrerequisites, AppError: login vagy token műveletek közben.

        Példa:
            >>> Auth().multi_factor_authentication(ip="203.0.113.10", user=mfa_payload)
        """
        return MultiFactorAuthentication_Class(ip=ip,user=user)()

    def logout(self,ip:str,user:UserLogout):
        """
        Aktív access/refresh token visszavonása (kijelentkezés).

        Paraméterek:
            ip: kliens IP címe.
            user: `schemas.IN.UserLogout` modell (access_token, refresh_token).

        Visszatérés:
            dict: `{"message": "Kijelentkezés sikeres."}` ha mindkét token visszavonásra került.
            None: ha a hívott szolgáltatás nem adott vissza True értéket.

        Kivételek:
            InvalidTokenError: érvénytelen, lejárt vagy már visszavont token esetén.

        Példa:
            >>> Auth().logout(ip="203.0.113.10", user=logout_payload)
        """
        auth_logout_result = Auth_Logout_Class(ip=ip,user=user)()
        if auth_logout_result == True:
            return {"message": "Kijelentkezés sikeres."}

    def verify_email(self,ip:str,user:UserVerifyEmail):
        """
        Email cím megerősítése token alapján.

        Paraméterek:
            ip: kliens IP címe.
            user: `schemas.IN.UserVerifyEmail` modell (email_verification_token).

        Visszatérés:
            dict: `{"message": "Az email cím megerősítése sikeres."}` ha a token érvényes.
            None: ha a hívott szolgáltatás nem adott vissza True értéket.

        Kivételek:
            AuthenticationError: lejárt/visszavont/használt token esetén.
            UserNotFoundError, DatabaseError: a felhasználó frissítése közben.

        Példa:
            >>> Auth().verify_email(ip="203.0.113.10", user=verify_payload)
        """
        email_verify_result = EmailVerify_Class(ip=ip,user=user)()
        if email_verify_result == True:
            return {"message": "Az email cím megerősítése sikeres."}

    def send_email_verification(self,ip:str,bearer: Bearer) -> dict[str,str]|None:
        """
        Email megerősítő token generálása és kiküldése a bejelentkezett felhasználónak.

        Paraméterek:
            ip: kliens IP címe.
            bearer: `schemas.IN.Bearer` - az aktuális access token.

        Visszatérés:
            dict: `{"message": "Email megerősítő levél elküldve."}` siker esetén.
            dict: státusz-kódot tartalmazó válasz, ha az email már megerősített vagy a user inaktív.
            None: ha a bearer vagy payload hiányos.

        Kivételek:
            MissingPrerequisites, FileAccessError, DatabaseError: email token generálás/küldés közben.

        Példa:
            >>> Auth().send_email_verification(ip="203.0.113.10", bearer=bearer_payload)
        """
        if isinstance(bearer.Bearer,str):
            payload = JWTTokenDecoded(ip=ip,token=bearer.Bearer)
            if payload:
                jti = payload.get("jti")
                if isinstance(jti,str):
                    user_id = str(GetUserIdFromJti(ip=ip,jti=jti)())
                    if isinstance(user_id,str):  # pyright: ignore[reportUnnecessaryIsInstance]
                        logger.debug(True,"user_id is str")
                        email_send_result = EmailSend_Class(ip=ip,user_id=user_id)()
                        logger.debug(True,f"EMAIL_SEND_RESULT: {email_send_result}")
                        if email_send_result == True:
                            return {"message": "Email megerősítő levél elküldve."}
                        if isinstance(email_send_result,dict):
                            return email_send_result


    def check_reset_token(self,ip:str,reset_token:str):
        """
        Reset token gyors érvényesség-ellenőrzése.

        Paraméterek:
            ip: kliens IP címe.
            reset_token: nyers reset token (hash előtt).

        Visszatérés:
            True vagy UUID: ha a token érvényes (UUID esetén a felhasználó azonosító).

        Kivételek:
            InvalidTokenError: érvénytelen vagy felhasznált token.
            AuthenticationError: lejárt token.
            UserNotFoundError: ha a tokenhez tartozó felhasználó nem létezik.

        Példa:
            >>> Auth().check_reset_token(ip="203.0.113.10", reset_token="raw-token")
        """
        return ResetPasswordTokenCheck(ip=ip,reset_token=SHACreate(reset_token))
