from enum import Enum


class AccountSecurityLogsAction(str, Enum):
    # ----------------------------
    # Auth / Session
    # ----------------------------
    LOGIN_SUCCESS = "LOGIN_SUCCESS"  # sikeres bejelentkezés
    # sikertelen bejelentkezés (bármely okból: rossz jelszó, lock, rate limit, stb.)
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT_SUCCESS = "LOGOUT_SUCCESS"  # sikeres kijelentkezés
    LOGOUT_FAILED = "LOGOUT_FAILED"  # logout hibás (pl. token invalid / session már lejárt)

    SESSION_CREATED = "SESSION_CREATED"  # ha külön logolod a session létrehozását (login után)
    SESSION_REFRESH = "SESSION_REFRESH"  # refresh token / access token megújítás siker
    # refresh sikertelen (expired/revoked/invalid)
    SESSION_REFRESH_FAILED = "SESSION_REFRESH_FAILED"
    # session visszavonva (logout all devices / admin / security event)
    SESSION_REVOKED = "SESSION_REVOKED"
    SESSION_EXPIRED = "SESSION_EXPIRED"  # session lejárt és emiatt action blokkolódott

    # ha invalid/expired tokennel próbálnak műveletet végezni (API hit)
    TOKEN_INVALID_USED = "TOKEN_INVALID_USED"

    # ----------------------------
    # Two Factor Authentication (2FA / MFA)
    # ----------------------------
    # amikor a művelethez kötelező 2FA és elindul a challenge
    TWO_FACTOR_AUTHENTICATION_REQUIRED = "TWO_FACTOR_AUTHENTICATION_REQUIRED"
    TWO_FACTOR_AUTHENTICATION_FAILED = "TWO_FACTOR_AUTHENTICATION_FAILED"  # hibás/lejárt/used kód
    TWO_FACTOR_AUTHENTICATION_SUCCESS = "TWO_FACTOR_AUTHENTICATION_SUCCESS"  # helyes kód
    # 2FA bekapcsolva (setup végén)
    TWO_FACTOR_AUTHENTICATION_ENABLED = "TWO_FACTOR_AUTHENTICATION_ENABLED"
    TWO_FACTOR_AUTHENTICATION_DISABLED = "TWO_FACTOR_AUTHENTICATION_DISABLED"  # 2FA kikapcsolva
    TWO_FACTOR_BACKUP_CODE_USED = "TWO_FACTOR_BACKUP_CODE_USED"  # backup/recovery code felhasználva
    TWO_FACTOR_BACKUP_CODE_FAILED = "TWO_FACTOR_BACKUP_CODE_FAILED"  # backup/recovery code hibás

    # ----------------------------
    # Account security state
    # ----------------------------
    LOCK_ACCOUNT = "LOCK_ACCOUNT"  # fiók lockolása (automata vagy admin)
    UNLOCK_ACCOUNT = "UNLOCK_ACCOUNT"  # fiók feloldása
    ACCOUNT_DISABLED = "ACCOUNT_DISABLED"  # fiók letiltása (suspended/disabled)
    ACCOUNT_ENABLED = "ACCOUNT_ENABLED"  # fiók újra engedélyezése
    ACCOUNT_BANNED = "ACCOUNT_BANNED"  # végleges/abuse jellegű tiltás
    ACCOUNT_UNBANNED = "ACCOUNT_UNBANNED"  # tiltás feloldása

    # ----------------------------
    # Forgot password / Reset password flow
    # ----------------------------
    FORGOT_PASSWORD = "FORGOT_PASSWORD"  # forgot-password flow elindítása (űrlap elküldve)
    # a request feldolgozva (pl. email kiküldés elindult)
    FORGOT_PASSWORD_SUCCESS = "FORGOT_PASSWORD_SUCCESS"
    # request hiba (rate limit, provider error, stb.)
    FORGOT_PASSWORD_FAILED = "FORGOT_PASSWORD_FAILED"

    # reset link / token felhasználása (oldal megnyitás / token ellenőrzés)
    FORGOT_PASSWORD_RESET_REQUEST = "FORGOT_PASSWORD_RESET_REQUEST"
    # jelszó reset siker (új jelszó beállítva)
    FORGOT_PASSWORD_RESET_SUCCESS = "FORGOT_PASSWORD_RESET_SUCCESS"
    # reset fail (token invalid/expired/used, policy fail)
    FORGOT_PASSWORD_RESET_FAILED = "FORGOT_PASSWORD_RESET_FAILED"

    # ----------------------------
    # Change password (bejelentkezett user)
    # ----------------------------
    # jelszócsere kezdeményezve (régi+új beküldve)
    CHANGE_PASSWORD_REQUEST = "CHANGE_PASSWORD_REQUEST"
    CHANGE_PASSWORD_SUCCESS = "CHANGE_PASSWORD_SUCCESS"  # jelszócsere siker
    # jelszócsere fail (régi rossz, policy fail, reauth kell)
    CHANGE_PASSWORD_FAILED = "CHANGE_PASSWORD_FAILED"

    # ----------------------------
    # Change email
    # ----------------------------
    # email csere indítva (új email beküldve / confirm email elküldve)
    CHANGE_EMAIL_REQUEST = "CHANGE_EMAIL_REQUEST"
    CHANGE_EMAIL_SUCCESS = "CHANGE_EMAIL_SUCCESS"  # email csere véglegesítve
    # email csere fail (token invalid, foglalt email, stb.)
    CHANGE_EMAIL_FAILED = "CHANGE_EMAIL_FAILED"
    # ha külön kezeled a confirm lépést (linkre kattintás)
    CHANGE_EMAIL_CONFIRMED = "CHANGE_EMAIL_CONFIRMED"

    # ----------------------------
    # Change username
    # ----------------------------
    CHANGE_USERNAME = "CHANGE_USERNAME"  # username csere indítva (request)
    CHANGE_USERNAME_SUCCESS = "CHANGE_USERNAME_SUCCESS"  # username csere siker
    # username csere fail (foglalt, invalid format)
    CHANGE_USERNAME_FAILED = "CHANGE_USERNAME_FAILED"

    # ----------------------------
    # Verification
    # ----------------------------
    EMAIL_VERIFICATION_REQUEST = "EMAIL_VERIFICATION_REQUEST"  # email verify link újrakérés / kiküldés
    # email verify siker (linkre kattintás)
    EMAIL_VERIFICATION_SUCCESS = "EMAIL_VERIFICATION_SUCCESS"
    # verify fail (token invalid/expired/used)
    EMAIL_VERIFICATION_FAILED = "EMAIL_VERIFICATION_FAILED"

    # ----------------------------
    # Risk / Abuse / Blocking
    # ----------------------------
    RATE_LIMIT_APPLIED = "RATE_LIMIT_APPLIED"  # amikor rate limit miatt blokkolod a kérést
    IP_BLOCKED = "IP_BLOCKED"  # IP tiltás élesítve (WAF/app)
    IP_UNBLOCKED = "IP_UNBLOCKED"  # IP tiltás feloldva
    # risk engine / detector trigger (geo, device, brute force, stb.)
    SUSPICIOUS_ACTIVITY_DETECTED = "SUSPICIOUS_ACTIVITY_DETECTED"
    # amikor egy konkrét requestet blokkoltál (pl. SQLi/XSS/CSRF miatt)
    REQUEST_BLOCKED = "REQUEST_BLOCKED"

    # ----------------------------
    # Permissions / Admin
    # ----------------------------
    PERMISSION_DENIED = "PERMISSION_DENIED"  # nincs jogosultsága egy művelethez
    ROLE_CHANGED = "ROLE_CHANGED"  # role változtatás (admin/user)
    PERMISSIONS_CHANGED = "PERMISSIONS_CHANGED"  # granular permission set változott
    ADMIN_ACTION = "ADMIN_ACTION"  # általános admin művelet (ha nincs külön action)

    # ----------------------------
    # System / Errors
    # ----------------------------
    SYSTEM_ERROR = "SYSTEM_ERROR"  # backend exception / ismeretlen hiba
    THIRD_PARTY_ERROR = "THIRD_PARTY_ERROR"  # captcha/email/sms provider hiba
    DATABASE_ERROR = "DATABASE_ERROR"  # DB hiba
