import json
import secrets
from datetime import timedelta

import redis as sync_redis
from core import config
from services.files.main import ObjectStorageClient

_redis = sync_redis.Redis(
    host=config.REDIS_HOST,
    port=int(config.REDIS_PORT),
    decode_responses=True,
)

TOKEN_TTL = 3600


class DownloadTokenService:

    def create_download_token(
        self,
        object_key: str,
        file_id: str,
        filename:str,
        mime_type:str,
        user_id: str,
        ip: str,
    ) -> str:
        token = secrets.token_urlsafe(32)
        data = {
            "object_key": object_key,
            "file_id": file_id,
            "filename": filename,
            "mime_type":mime_type,
            "user_id": user_id,
            "ip": ip,
        }
        _redis.setex(f"dl_token:{token}", TOKEN_TTL, json.dumps(data))
        return token

    def redeem_token(
        self,
        token: str,
        ip: str,
    ) -> str | None:
        key = f"dl_token:{token}"
        raw = _redis.get(key)
        if raw is None:
            return None

        assert isinstance(raw, str)
        data = json.loads(raw)

        # SECURITY: egyszer használatos token — mindenképp töröljük.
        _redis.delete(key)

        # SECURITY: a token IP-hez kötött; ha más IP váltja be, elutasítjuk.
        if data.get("ip") and data["ip"] != ip:
            return None

        storage = ObjectStorageClient()
        return storage.presigned_get_url(
            object_key=data["object_key"],
            expires_in=timedelta(seconds=60),
            filename=data["filename"],
            mime_type=data["mime_type"]
        )
