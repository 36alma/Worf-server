from db.session import SessionLocal
from schemas import UserAccessTokenCreate
import datetime
from core import config
import jwt
from models import oauth_access_tokens_model
# class NewAccessTokenCreate():
#     def __new__(cls,payload:dict[str,int|str], user:UserAccessTokenCreate,expires_at:datetime.datetime) -> str:
#         with SessionLocal() as session:
#             access_token_hash = jwt.encode(payload=payload,key=config.AUTH_JWT_SECRET,algorithm=config.AUTH_JWT_ALGORITHM)
#             new_access_token = oauth_access_tokens_model.OAuthAccessToken(
#                 user_id= payload["user_id"],
#                 client_id= user.client_id,
#                 name= user.client_name,
#                 scopes= user.scope,
#                 expires_at = expires_at,
#                 token = access_token_hash
#             )
#             session.add(new_access_token)
#             session.commit()
#             session.refresh(new_access_token)
#         return access_token_hash