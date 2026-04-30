from enum import Enum

class AccountSecurityLogsAction(str, Enum):
    # ----------------------------
    # Auth / Session
    # ----------------------------
    LOGIN_SUCCESS = "LOGIN_SUCCESS"  # sikeres bejelentkezés
    LOGIN_FAILED = "LOGIN_FAILED"  # sikertelen bejelentkezés (bármely okból: rossz jelszó, lock, rate limit, stb.)
    LOGOUT_SUCCESS = "LOGOUT_SUCCESS"  # sikeres kijelentkezés
    LOGOUT_FAILED = "LOGOUT_FAILED"  # logout hibás (pl. token invalid / session már lejárt)

    SESSION_CREATED = "SESSION_CREATED"  # ha külön logolod a session létrehozását (login után)
    SESSION_REFRESH = "SESSION_REFRESH"  # refresh token / access token megújítás siker
    SESSION_REFRESH_FAILED = "SESSION_REFRESH_FAILED"  # refresh sikertelen (expired/revoked/invalid)
    SESSION_REVOKED = "SESSION_REVOKED"  # session visszavonva (logout all devices / admin / security event)
    SESSION_EXPIRED = "SESSION_EXPIRED"  # session lejárt és emiatt action blokkolódott

    TOKEN_INVALID_USED = "TOKEN_INVALID_USED"  # ha invalid/expired tokennel próbálnak műveletet végezni (API hit)

    # ----------------------------
    # Two Factor Authentication (2FA / MFA)
    # ----------------------------
    TWO_FACTOR_AUTHENTICATION_REQUIRED = "TWO_FACTOR_AUTHENTICATION_REQUIRED"  # amikor a művelethez kötelező 2FA és elindul a challenge
    TWO_FACTOR_AUTHENTICATION_FAILED = "TWO_FACTOR_AUTHENTICATION_FAILED"  # hibás/lejárt/used kód
    TWO_FACTOR_AUTHENTICATION_SUCCESS = "TWO_FACTOR_AUTHENTICATION_SUCCESS"  # helyes kód
    TWO_FACTOR_AUTHENTICATION_ENABLED = "TWO_FACTOR_AUTHENTICATION_ENABLED"  # 2FA bekapcsolva (setup végén)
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
    FORGOT_PASSWORD_SUCCESS = "FORGOT_PASSWORD_SUCCESS"  # a request feldolgozva (pl. email kiküldés elindult)
    FORGOT_PASSWORD_FAILED = "FORGOT_PASSWORD_FAILED"  # request hiba (rate limit, provider error, stb.)

    FORGOT_PASSWORD_RESET_REQUEST = "FORGOT_PASSWORD_RESET_REQUEST"  # reset link / token felhasználása (oldal megnyitás / token ellenőrzés)
    FORGOT_PASSWORD_RESET_SUCCESS = "FORGOT_PASSWORD_RESET_SUCCESS"  # jelszó reset siker (új jelszó beállítva)
    FORGOT_PASSWORD_RESET_FAILED = "FORGOT_PASSWORD_RESET_FAILED"  # reset fail (token invalid/expired/used, policy fail)

    # ----------------------------
    # Change password (bejelentkezett user)
    # ----------------------------
    CHANGE_PASSWORD_REQUEST = "CHANGE_PASSWORD_REQUEST"  # jelszócsere kezdeményezve (régi+új beküldve)
    CHANGE_PASSWORD_SUCCESS = "CHANGE_PASSWORD_SUCCESS"  # jelszócsere siker
    CHANGE_PASSWORD_FAILED = "CHANGE_PASSWORD_FAILED"  # jelszócsere fail (régi rossz, policy fail, reauth kell)

    # ----------------------------
    # Change email
    # ----------------------------
    CHANGE_EMAIL_REQUEST = "CHANGE_EMAIL_REQUEST"  # email csere indítva (új email beküldve / confirm email elküldve)
    CHANGE_EMAIL_SUCCESS = "CHANGE_EMAIL_SUCCESS"  # email csere véglegesítve
    CHANGE_EMAIL_FAILED = "CHANGE_EMAIL_FAILED"  # email csere fail (token invalid, foglalt email, stb.)
    CHANGE_EMAIL_CONFIRMED = "CHANGE_EMAIL_CONFIRMED"  # ha külön kezeled a confirm lépést (linkre kattintás)

    # ----------------------------
    # Change username
    # ----------------------------
    CHANGE_USERNAME = "CHANGE_USERNAME"  # username csere indítva (request)
    CHANGE_USERNAME_SUCCESS = "CHANGE_USERNAME_SUCCESS"  # username csere siker
    CHANGE_USERNAME_FAILED = "CHANGE_USERNAME_FAILED"  # username csere fail (foglalt, invalid format)
    
    # ----------------------------
    # Verification 
    # ----------------------------
    EMAIL_VERIFICATION_REQUEST = "EMAIL_VERIFICATION_REQUEST"  # email verify link újrakérés / kiküldés
    EMAIL_VERIFICATION_SUCCESS = "EMAIL_VERIFICATION_SUCCESS"  # email verify siker (linkre kattintás)
    EMAIL_VERIFICATION_FAILED = "EMAIL_VERIFICATION_FAILED"  # verify fail (token invalid/expired/used)

    # ----------------------------
    # Risk / Abuse / Blocking
    # ----------------------------
    RATE_LIMIT_APPLIED = "RATE_LIMIT_APPLIED"  # amikor rate limit miatt blokkolod a kérést
    IP_BLOCKED = "IP_BLOCKED"  # IP tiltás élesítve (WAF/app)
    IP_UNBLOCKED = "IP_UNBLOCKED"  # IP tiltás feloldva
    SUSPICIOUS_ACTIVITY_DETECTED = "SUSPICIOUS_ACTIVITY_DETECTED"  # risk engine / detector trigger (geo, device, brute force, stb.)
    REQUEST_BLOCKED = "REQUEST_BLOCKED"  # amikor egy konkrét requestet blokkoltál (pl. SQLi/XSS/CSRF miatt)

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
