import re
import secrets
import uuid
from datetime import datetime, timedelta
from typing import List
from uuid import UUID
from sqlalchemy import or_
from sqlalchemy.orm import Session
from core import (AuthenticationError,InvalidCredentialsError,InvalidTokenError,UserNotFoundError,logger,passwordmanger,)
from core.config import config
from db.session import SessionLocal
from models import (forget_password_tokens_model,oauth_access_tokens_model,oauth_refresh_tokens_model,oauthclient_model,user_model,)
from schemas import (MessageResponse,PasswordResetTokenResponse,TokenResponse,User,UserAccessToken,UserForgetPassword,UserForgetPassword_SP,UserLogin,UserResponse,)


class Auth:
    """Felhasználó hitelesítési szolgáltatások."""

    ACCESS_TOKEN_TTL_MINUTES = 15
    REFRESH_TOKEN_TTL_DAYS = 30
    PASSWORD_RESET_TOKEN_MINUTES = 30

    def __init__(self) -> None:
        self._timezone = config.Timezone_OBJ
        logger.debug("Auth services init")
    
    def create_user(self,user:User) -> UserResponse: # pyright: ignore[reportUnusedFunction]
        fullname_valid = self.__fullnamecheck__(user.fullname)
        email_valid = self.__emailcheck__(user.email)
        if not fullname_valid:
            raise AuthenticationError("A megadott teljes név nem érvényes.")
        if not email_valid:
            raise AuthenticationError("A megadott email cím nem érvényes.")

        username = user.username.strip() if hasattr(user, "username") else ""
        if not username:
            username = self.__usernamecreate__(user.fullname)
        normalized_email = self.__normalize_email(user.email)
        hashed_password = passwordmanger.Hasher(user.password)

        with SessionLocal() as session:
            try:
                existing_user = session.query(user_model.User).filter(
                    or_(
                        user_model.User.email == normalized_email,
                        user_model.User.username == username,
                    )
                ).first()
                if existing_user:
                    if existing_user.email == normalized_email:
                        raise AuthenticationError("A megadott email cím már regisztrált.")
                    raise AuthenticationError("A megadott felhasználónév már foglalt.")

                new_user = user_model.User(
                    full_name=user.fullname.strip(),
                    email=normalized_email,
                    username=username,
                    password=hashed_password,
                )
                session.add(new_user)
                session.commit()
                session.refresh(new_user)
                return UserResponse(
                    id=str(new_user.id),
                    username=new_user.username,
                    email=new_user.email,
                    full_name=new_user.full_name,
                )
            except Exception:
                session.rollback()
                raise
     
    def login_user(self, user:UserLogin) -> TokenResponse: # pyright: ignore[reportUnusedFunction]
        self.__validate_grant_type(user.grant_type, expected="password")
        if not self.__emailcheck__(user.email):
            raise AuthenticationError("A megadott email cím nem érvényes.")

        normalized_email = self.__normalize_email(user.email)
        requested_scopes = self.__parse_scope(user.scope)

        with SessionLocal() as session:
            try:
                db_user = session.query(user_model.User).filter(
                    user_model.User.email == normalized_email
                ).first()
                if not db_user:
                    raise UserNotFoundError("A megadott email címhez nem található felhasználó.")
                if not db_user.is_active:
                    raise AuthenticationError("A felhasználói fiók inaktív.")
                if not self.__passwordcheck__(db_user.password, user.password):
                    raise InvalidCredentialsError("Érvénytelen jelszó.")

                client = self.__get_client(
                    session=session,
                    client_id=user.client_id,
                    client_secret=user.client_secret,
                    require_password_client=True,
                )
                self.__revoke_active_tokens(session, UUID(db_user.id), UUID(client.id))
                db_user.last_login = self.__now()
                token_payload = self.__issue_tokens(
                    session=session,
                    db_user=db_user,
                    client=client,
                    scopes=requested_scopes,
                )
                session.commit()
                return token_payload
            except Exception:
                session.rollback()
                raise
        
    def forget_password(self,user:UserForgetPassword) -> PasswordResetTokenResponse: # pyright: ignore[reportUnusedFunction]
        if not self.__emailcheck__(user.email):
            raise AuthenticationError("A megadott email cím nem érvényes.")

        normalized_email = self.__normalize_email(user.email)
        with SessionLocal() as session:
            try:
                db_user = session.query(user_model.User).filter(
                    user_model.User.email == normalized_email
                ).first()
                if not db_user:
                    raise UserNotFoundError("A megadott email címhez nem található felhasználó.")

                tokens = session.query(forget_password_tokens_model.ForgetPasswordToken).filter(
                    forget_password_tokens_model.ForgetPasswordToken.user_id == db_user.id,
                    forget_password_tokens_model.ForgetPasswordToken.used == False, # noqa: E712
                ).all()
                for token in tokens:
                    token.used = True

                reset_token = passwordmanger.GenerateToken()
                new_token = forget_password_tokens_model.ForgetPasswordToken(
                    user_id=db_user.id,
                    token=reset_token,
                    expires_at=self.__now() + timedelta(minutes=self.PASSWORD_RESET_TOKEN_MINUTES),
                    used=False,
                )
                session.add(new_token)
                session.commit()
                return PasswordResetTokenResponse(
                    message="Jelszó visszaállító token létrehozva.",
                    reset_token=reset_token,  # TODO: cseréld le email küldésre
                )
            except Exception:
                session.rollback()
                raise
        
    def reset_password(self,user:UserForgetPassword_SP) -> MessageResponse: # pyright: ignore[reportUnusedFunction]
        if user.newpassword != user.newpassword_rep:
            raise AuthenticationError("Az új jelszavak nem egyeznek.")

        now = self.__now()
        with SessionLocal() as session:
            try:
                db_user_token = session.query(forget_password_tokens_model.ForgetPasswordToken).filter(
                    forget_password_tokens_model.ForgetPasswordToken.token == user.token,
                    forget_password_tokens_model.ForgetPasswordToken.used == False, # noqa: E712
                ).first()
                if not db_user_token:
                    raise InvalidTokenError("Érvénytelen jelszó visszaállító token.")
                if now >= db_user_token.expires_at:
                    raise AuthenticationError("A jelszó visszaállító token lejárt.")

                db_user = session.query(user_model.User).filter(
                    user_model.User.id == db_user_token.user_id
                ).first()
                if not db_user:
                    raise UserNotFoundError("A felhasználó nem található a jelszó visszaállítása során.")

                db_user.password = passwordmanger.Hasher(user.newpassword)
                db_user_token.used = True
                session.commit()
                return MessageResponse(message="A jelszó sikeresen frissítve.")
            except Exception:
                session.rollback()
                raise
        
    def access_token(self,user:UserAccessToken) -> TokenResponse:
        self.__validate_grant_type(user.grant_type, expected="refresh_token")
        requested_scopes = self.__parse_scope(user.scope)
        provided_refresh_token = user.refresh_token.strip()
        if not provided_refresh_token:
            raise InvalidTokenError("A frissítő token megadása kötelező.")

        with SessionLocal() as session: 
            try:
                refresh_token = session.query(oauth_refresh_tokens_model.OAuthRefreshToken).filter(
                    oauth_refresh_tokens_model.OAuthRefreshToken.id == provided_refresh_token
                ).first()
                if not refresh_token:
                    raise InvalidTokenError("Érvénytelen frissítő token.")
                if refresh_token.revoked:
                    raise InvalidTokenError("A frissítő token visszavonásra került.")
                if refresh_token.expires_at <= self.__now():
                    raise InvalidTokenError("A frissítő token lejárt.")

                access_token = refresh_token.access_token
                if not access_token or access_token.revoked:
                    raise InvalidTokenError("A frissítő tokenhez nem található aktív hozzáférési token.")

                client = self.__get_client(
                    session=session,
                    client_id=user.client_id,
                    client_secret=user.client_secret,
                    require_password_client=False,
                )
                if str(access_token.client_id) != str(client.id):
                    raise AuthenticationError("A tokenhez tartozó kliens eltér a megadottól.")

                resolved_scope = self.__resolve_scope(requested_scopes, access_token.scopes or [])
                refresh_token.revoked = True
                access_token.revoked = True

                token_payload = self.__issue_tokens(
                    session=session,
                    db_user=access_token.user,
                    client=client,
                    scopes=resolved_scope,
                )
                session.commit()
                return token_payload
            except Exception:
                session.rollback()
                raise
    
    def __fullnamecheck__(self,text:str) -> bool:
        cleaned = text.strip()
        if re.match(r"^[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+(?:\s[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+)+$",cleaned):
            return True
        elif not re.match(r"^[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+(?:\s[A-ZÁÉÍÓÖŐÚÜŰ][a-záéíóöőúüű]+)+$",cleaned):
            return False
        else:
            raise AuthenticationError("Ismeretlen hiba történt az teljes név ellenőrzése során.")
    
    def __emailcheck__(self,email:str) -> bool:
        if re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$",email):
            return True
        elif not re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$",email):
            return False
        else:
            raise AuthenticationError("Ismeretlen hiba történt az email ellenőrzése során.")
    
    def __passwordcheck__(self,password_hash:str,user_password:str) -> bool:
        return passwordmanger.Check(db_passsword=password_hash,user_password=user_password)

    def __usernamecreate__(self,fullname:str):
        return fullname.lower().replace(" ","").strip()

    def __normalize_email(self, email: str) -> str:
        return email.strip().lower()

    def __parse_scope(self, scope: str) -> List[str]:
        return [item for item in (scope or "").split() if item]

    def __resolve_scope(self, requested: List[str], allowed: List[str]) -> List[str]:
        if not requested:
            return allowed
        allowed_set = set(allowed or [])
        requested_set = set(requested)
        if not requested_set.issubset(allowed_set):
            raise AuthenticationError("A kért scope nem engedélyezett.")
        return list(requested_set)

    def __validate_grant_type(self, provided: str, expected: str) -> None:
        if (provided or "").strip().lower() != expected:
            raise AuthenticationError("Érvénytelen grant_type.")

    def __get_client(
        self,
        session: Session,
        client_id: str,
        client_secret: str,
        *,
        require_password_client: bool,
    ) -> oauthclient_model.OAuthClient:
        try:
            client_uuid = uuid.UUID(client_id)
        except (ValueError, TypeError):
            raise AuthenticationError("Érvénytelen kliens azonosító.")

        client = session.query(oauthclient_model.OAuthClient).filter(
            oauthclient_model.OAuthClient.id == client_uuid
        ).first()
        if not client:
            raise AuthenticationError("A kliens nem található.")
        if client.revoked:
            raise AuthenticationError("A kliens visszavonásra került.")
        if client.secret != client_secret:
            raise AuthenticationError("Érvénytelen kliens hitelesítő adatok.")
        if require_password_client and not client.password_client:
            raise AuthenticationError("A kliens nem támogatja a password grant típusú bejelentkezést.")
        return client

    def __revoke_active_tokens(self, session: Session, user_id: uuid.UUID, client_id: uuid.UUID) -> None:
        tokens: List[oauth_access_tokens_model.OAuthAccessToken] = session.query(oauth_access_tokens_model.OAuthAccessToken).filter(
            oauth_access_tokens_model.OAuthAccessToken.user_id == user_id,
            oauth_access_tokens_model.OAuthAccessToken.client_id == client_id,
            oauth_access_tokens_model.OAuthAccessToken.revoked == False, # noqa: E712
        ).all()
        for token in tokens:
            token.revoked = True
            if token.refresh_token:
                token.refresh_token.revoked = True

    def __issue_tokens(
        self,
        session: Session,
        db_user: user_model.User,
        client: oauthclient_model.OAuthClient,
        scopes: List[str],
    ) -> TokenResponse:
        scopes = scopes or []
        now = self.__now()
        access_expires_at = now + timedelta(minutes=self.ACCESS_TOKEN_TTL_MINUTES)
        refresh_expires_at = now + timedelta(days=self.REFRESH_TOKEN_TTL_DAYS)
        access_token_value = self.__generate_token_value()
        refresh_token_value = self.__generate_token_value()

        access_token = oauth_access_tokens_model.OAuthAccessToken(
            user_id=db_user.id,
            client_id=client.id,
            name=f"{client.name} access token",
            scopes=scopes,
            revoked=False,
            expires_at=access_expires_at,
            token=access_token_value,
        )
        session.add(access_token)
        session.flush()

        refresh_token = oauth_refresh_tokens_model.OAuthRefreshToken(
            id=refresh_token_value,
            access_token_id=access_token.id,
            revoked=False,
            expires_at=refresh_expires_at,
        )
        session.add(refresh_token)
        session.flush()

        return self.__token_payload(
            access_token_value=access_token_value,
            refresh_token_value=refresh_token_value,
            scopes=scopes,
        )

    def __token_payload(self, access_token_value: str, refresh_token_value: str, scopes: List[str]) -> TokenResponse:
        return TokenResponse(
            token_type="Bearer",
            access_token=access_token_value,
            expires_in=self.ACCESS_TOKEN_TTL_MINUTES * 60,
            refresh_token=refresh_token_value,
            scope=" ".join(scopes),
        )

    def __generate_token_value(self) -> str:
        return secrets.token_urlsafe(48)

    def __now(self) -> datetime:
        return datetime.now(self._timezone)
