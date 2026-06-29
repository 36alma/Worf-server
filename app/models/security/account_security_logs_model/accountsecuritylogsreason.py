from enum import Enum


class AccountSecurityLogsReason(str, Enum):
    # ----------------------------
    # Password (policy / minőség)
    # ----------------------------
    PASSWORD_POLICY_SUCCESS = "PASSWORD_POLICY_SUCCESS"  # ha a jelszó megfelel a policy-nek
    INCORRECT_PASSWORD_MIN_LENGTH = "INCORRECT_PASSWORD_MIN_LENGTH"  # ha a jelszó hossza < min_length
    INCORRECT_PASSWORD_MIN_LOWERCASE = "INCORRECT_PASSWORD_MIN_LOWERCASE"  # ha nincs elég kisbetű
    INCORRECT_PASSWORD_MIN_UPPERCASE = "INCORRECT_PASSWORD_MIN_UPPERCASE"  # ha nincs elég nagybetű
    INCORRECT_PASSWORD_MIN_DIGITS = "INCORRECT_PASSWORD_MIN_DIGITS"  # ha nincs elég számjegy
    INCORRECT_PASSWORD_MIN_SYMBOLS = "INCORRECT_PASSWORD_MIN_SYMBOLS"  # ha nincs elég szimbólum
    # ha sérül a policy, de nem akarod/ tudod specifikálni
    INCORRECT_PASSWORD_POLICY = "INCORRECT_PASSWORD_POLICY"

    # ha a user újrahasznosít korábbi jelszót (password history)
    PASSWORD_REUSED = "PASSWORD_REUSED"
    PASSWORD_TOO_COMMON = "PASSWORD_TOO_COMMON"  # ha túl gyakori jelszó (common-password list)
    # ha kompromittált listán szerepel (pl. breach check)
    PASSWORD_COMPROMISED = "PASSWORD_COMPROMISED"
    # ha tartalmazza a username/email/nev részét
    PASSWORD_CONTAINS_IDENTIFIER = "PASSWORD_CONTAINS_IDENTIFIER"
    # ha az új jelszó megegyezik a régivel (ha külön kezeled)
    PASSWORD_SAME_AS_OLD = "PASSWORD_SAME_AS_OLD"

    # ----------------------------
    # Authentication / Login
    # ----------------------------
    AUTH_SUCCESS = "AUTH_SUCCESS"  # sikeres bejelentkezés
    # ha login azonosító+jelszó nem stimmel (egyben, anti-enumeration miatt is jó)
    AUTH_INVALID_CREDENTIALS = "AUTH_INVALID_CREDENTIALS"
    # ha belső logban külön akarod látni, hogy nem létező userre ment a próbálkozás
    AUTH_USER_NOT_FOUND = "AUTH_USER_NOT_FOUND"
    # ha létező user, de rossz jelszó (belső loghoz)
    AUTH_PASSWORD_MISMATCH = "AUTH_PASSWORD_MISMATCH"
    # ha a rendszer tiltja a login-t verifikálatlan e-mailnél
    AUTH_EMAIL_NOT_VERIFIED = "AUTH_EMAIL_NOT_VERIFIED"
    AUTH_PHONE_NOT_VERIFIED = "AUTH_PHONE_NOT_VERIFIED"  # ha phone verify szükséges a loginhoz
    # ha login/érzékeny művelet előtt kötelező a 2FA, de nincs megadva
    AUTH_MFA_REQUIRED = "AUTH_MFA_REQUIRED"
    AUTH_CAPTCHA_REQUIRED = "AUTH_CAPTCHA_REQUIRED"  # ha kockázat miatt captcha-t kérsz
    AUTH_CAPTCHA_FAILED = "AUTH_CAPTCHA_FAILED"  # ha captcha ellenőrzés nem sikerül
    # ha túl sok login próbálkozás rövid idő alatt (rate limit)
    AUTH_RATE_LIMITED = "AUTH_RATE_LIMITED"
    # ha mintázat alapján brute-force gyanú (pl. sok user/1 IP)
    AUTH_BRUTE_FORCE_SUSPECTED = "AUTH_BRUTE_FORCE_SUSPECTED"

    # ----------------------------
    # Two Factor Authentication (2FA / MFA)
    # ----------------------------
    TWO_FACTOR_AUTHENTICATION_SUCCESS = "TWO_FACTOR_AUTHENTICATION_SUCCESS"  # sikeres 2FA bejelentkezés
    # általános 2FA hiba (ha nem specifikálsz)
    INCORRECT_TWO_FACTOR_AUTHENTICATION = "INCORRECT_TWO_FACTOR_AUTHENTICATION"
    # rossz kód (de nem expired/used)
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE"
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_EXPIRED = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_EXPIRED"  # lejárt kód
    # replay / már felhasznált kód
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_USED = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_USED"
    # hibás formátum (nem szám, rossz hossz)
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID"
    # invalid + expired (ha így kezeled)
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID_EXPIRED = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID_EXPIRED"
    # invalid + used (ha így kezeled)
    INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID_USED = "INCORRECT_TWO_FACTOR_AUTHENTICATION_CODE_INVALID_USED"

    # ha kódot küld, de a usernél nincs bekapcsolva 2FA
    TWO_FACTOR_NOT_ENABLED = "TWO_FACTOR_NOT_ENABLED"
    # ha 2FA setup flow nincs véglegesítve (pl. secret létrejött, de nincs confirm)
    TWO_FACTOR_SETUP_NOT_CONFIRMED = "TWO_FACTOR_SETUP_NOT_CONFIRMED"
    TWO_FACTOR_BACKUP_CODE_INVALID = "TWO_FACTOR_BACKUP_CODE_INVALID"  # ha backup/recovery code hibás
    TWO_FACTOR_BACKUP_CODE_USED = "TWO_FACTOR_BACKUP_CODE_USED"  # ha backup code már fel lett használva
    # ha túl sok 2FA próbálkozás van (külön limittel)
    TWO_FACTOR_RATE_LIMITED = "TWO_FACTOR_RATE_LIMITED"

    # ----------------------------
    # Forgot Password (reset flow)
    # ----------------------------
    FORGOT_PASSWORD_SUCCESS = "FORGOT_PASSWORD_SUCCESS"  # sikeres forgot-password flow
    INCORRECT_FORGOT_PASSWORD = "INCORRECT_FORGOT_PASSWORD"  # általános forgot-password flow hiba
    INCORRECT_FORGOT_PASSWORD_TOKEN = "INCORRECT_FORGOT_PASSWORD_TOKEN"  # token gond általánosan
    INCORRECT_FORGOT_PASSWORD_TOKEN_EXPIRED = "INCORRECT_FORGOT_PASSWORD_TOKEN_EXPIRED"  # reset token lejárt
    # reset token már felhasznált / revoked
    INCORRECT_FORGOT_PASSWORD_TOKEN_USED = "INCORRECT_FORGOT_PASSWORD_TOKEN_USED"
    # token hibás / manipulált / nem található
    INCORRECT_FORGOT_PASSWORD_TOKEN_INVALID = "INCORRECT_FORGOT_PASSWORD_TOKEN_INVALID"

    # túl sok reset kérés (user/IP alapú limit)
    FORGOT_PASSWORD_RATE_LIMITED = "FORGOT_PASSWORD_RATE_LIMITED"
    # e-mail küldés hiba (SMTP/provider)
    FORGOT_PASSWORD_DELIVERY_FAILED = "FORGOT_PASSWORD_DELIVERY_FAILED"
    # pl. SSO-only accountnál nem engeded a resetet
    FORGOT_PASSWORD_USER_NOT_ELIGIBLE = "FORGOT_PASSWORD_USER_NOT_ELIGIBLE"

    # ----------------------------
    # Change Password
    # ----------------------------
    CHANGE_PASSWORD_SUCCESS = "CHANGE_PASSWORD_SUCCESS"  # sikeres change-password flow
    INCORRECT_CHANGE_PASSWORD = "INCORRECT_CHANGE_PASSWORD"  # általános change-password hiba
    INCORRECT_CHANGE_PASSWORD_TOKEN = "INCORRECT_CHANGE_PASSWORD_TOKEN"  # token gond általánosan
    INCORRECT_CHANGE_PASSWORD_TOKEN_EXPIRED = "INCORRECT_CHANGE_PASSWORD_TOKEN_EXPIRED"  # token lejárt
    INCORRECT_CHANGE_PASSWORD_TOKEN_USED = "INCORRECT_CHANGE_PASSWORD_TOKEN_USED"  # token már felhasznált
    INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID = "INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID"  # token hibás / manipulált
    INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID_EXPIRED = "INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID_EXPIRED"  # invalid + expired
    INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID_USED = "INCORRECT_CHANGE_PASSWORD_TOKEN_INVALID_USED"  # invalid + used

    # ha “recent login” kell (pl. 10 perc)
    CHANGE_PASSWORD_REAUTH_REQUIRED = "CHANGE_PASSWORD_REAUTH_REQUIRED"
    # ha régi jelszó ellenőrzés nem stimmel
    CHANGE_PASSWORD_OLD_PASSWORD_MISMATCH = "CHANGE_PASSWORD_OLD_PASSWORD_MISMATCH"
    CHANGE_PASSWORD_RATE_LIMITED = "CHANGE_PASSWORD_RATE_LIMITED"  # túl sok próbálkozás / kérés

    # ----------------------------
    # Change Email
    # ----------------------------
    CHANGE_EMAIL_SUCCESS = "CHANGE_EMAIL_SUCCESS"  # sikeres change-email flow
    INCORRECT_CHANGE_EMAIL = "INCORRECT_CHANGE_EMAIL"  # általános email csere hiba
    INCORRECT_CHANGE_EMAIL_TOKEN = "INCORRECT_CHANGE_EMAIL_TOKEN"
    INCORRECT_CHANGE_EMAIL_TOKEN_EXPIRED = "INCORRECT_CHANGE_EMAIL_TOKEN_EXPIRED"
    INCORRECT_CHANGE_EMAIL_TOKEN_USED = "INCORRECT_CHANGE_EMAIL_TOKEN_USED"
    INCORRECT_CHANGE_EMAIL_TOKEN_INVALID = "INCORRECT_CHANGE_EMAIL_TOKEN_INVALID"
    INCORRECT_CHANGE_EMAIL_TOKEN_INVALID_EXPIRED = "INCORRECT_CHANGE_EMAIL_TOKEN_INVALID_EXPIRED"
    INCORRECT_CHANGE_EMAIL_TOKEN_INVALID_USED = "INCORRECT_CHANGE_EMAIL_TOKEN_INVALID_USED"

    CHANGE_EMAIL_INVALID_FORMAT = "CHANGE_EMAIL_INVALID_FORMAT"  # ha nem valid email formátum
    CHANGE_EMAIL_ALREADY_IN_USE = "CHANGE_EMAIL_ALREADY_IN_USE"  # ha az új email foglalt
    CHANGE_EMAIL_REAUTH_REQUIRED = "CHANGE_EMAIL_REAUTH_REQUIRED"  # ha friss újra-auth kell
    CHANGE_EMAIL_RATE_LIMITED = "CHANGE_EMAIL_RATE_LIMITED"  # túl sok email csere kérés
    CHANGE_EMAIL_DELIVERY_FAILED = "CHANGE_EMAIL_DELIVERY_FAILED"  # confirm email kiküldése nem ment

    # ----------------------------
    # Change Username
    # ----------------------------
    CHANGE_USERNAME_SUCCESS = "CHANGE_USERNAME_SUCCESS"  # sikeres change-username flow
    INCORRECT_CHANGE_USERNAME = "INCORRECT_CHANGE_USERNAME"  # általános username csere hiba
    INCORRECT_CHANGE_USERNAME_TOKEN = "INCORRECT_CHANGE_USERNAME_TOKEN"
    INCORRECT_CHANGE_USERNAME_TOKEN_EXPIRED = "INCORRECT_CHANGE_USERNAME_TOKEN_EXPIRED"
    INCORRECT_CHANGE_USERNAME_TOKEN_USED = "INCORRECT_CHANGE_USERNAME_TOKEN_USED"
    INCORRECT_CHANGE_USERNAME_TOKEN_INVALID = "INCORRECT_CHANGE_USERNAME_TOKEN_INVALID"
    INCORRECT_CHANGE_USERNAME_TOKEN_INVALID_EXPIRED = "INCORRECT_CHANGE_USERNAME_TOKEN_INVALID_EXPIRED"
    INCORRECT_CHANGE_USERNAME_TOKEN_INVALID_USED = "INCORRECT_CHANGE_USERNAME_TOKEN_INVALID_USED"

    CHANGE_USERNAME_INVALID_FORMAT = "CHANGE_USERNAME_INVALID_FORMAT"  # ha tiltott karakterek/hossz/minta
    CHANGE_USERNAME_ALREADY_IN_USE = "CHANGE_USERNAME_ALREADY_IN_USE"  # ha foglalt
    # ha reserved szó (admin, root), vagy policy tiltja
    CHANGE_USERNAME_NOT_ALLOWED = "CHANGE_USERNAME_NOT_ALLOWED"
    CHANGE_USERNAME_RATE_LIMITED = "CHANGE_USERNAME_RATE_LIMITED"  # túl sok username csere

    # ----------------------------
    # Session / Token (API, auth tokenek)
    # ----------------------------
    SESSION_CREATED = "SESSION_CREATED"  # ha session létrejött (login után)
    TOKEN_MISSING = "TOKEN_MISSING"  # ha nincs Authorization / cookie token, pedig kellene
    TOKEN_INVALID = "TOKEN_INVALID"  # ha nem parse-olható / signature mismatch (általános)
    TOKEN_EXPIRED = "TOKEN_EXPIRED"  # ha lejárt
    TOKEN_REVOKED = "TOKEN_REVOKED"  # ha visszavont (logout all devices, admin revoke, stb.)
    TOKEN_NOT_YET_VALID = "TOKEN_NOT_YET_VALID"  # ha “nbf” jellegű, még nem érvényes
    # ha rossz flow-hoz használja (pl. reset tokennel email change)
    TOKEN_PURPOSE_MISMATCH = "TOKEN_PURPOSE_MISMATCH"
    TOKEN_USER_MISMATCH = "TOKEN_USER_MISMATCH"  # ha token user_id nem egyezik a cél userrel
    TOKEN_REPLAY_DETECTED = "TOKEN_REPLAY_DETECTED"  # ha egyszer használatos token újra felbukkan

    SESSION_EXPIRED = "SESSION_EXPIRED"  # ha session TTL lejárt
    SESSION_REVOKED = "SESSION_REVOKED"  # ha session-t admin/user megszüntette
    # ha session limitet lépsz (pl. max 5 eszköz)
    CONCURRENT_SESSION_LIMIT_REACHED = "CONCURRENT_SESSION_LIMIT_REACHED"

    # ----------------------------
    # Account state
    # ----------------------------
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"  # ha account locked állapotban van
    ACCOUNT_DISABLED = "ACCOUNT_DISABLED"  # ha disabled/suspended
    ACCOUNT_BANNED = "ACCOUNT_BANNED"  # ha tiltott (policy/abuse)

    # ----------------------------
    # Security / Abuse detection
    # ----------------------------
    # ha VPN/Tor/hosting/proxy/reputation alapján “nem valós” IP
    NON_REAL_IP_ADDRESS_USED = "NON_REAL_IP_ADDRESS_USED"
    IP_BLOCKED = "IP_BLOCKED"  # ha az IP tiltólistán van (WAF/iptables/app-ban)
    USER_AGENT_SUSPICIOUS = "USER_AGENT_SUSPICIOUS"  # ha bot/szokatlan UA mintázat
    GEO_ANOMALY = "GEO_ANOMALY"  # ha ország/region anomália (pl. “new country”)
    IMPOSSIBLE_TRAVEL = "IMPOSSIBLE_TRAVEL"  # ha rövid időn belül földrajzilag lehetetlen ugrás
    NEW_DEVICE_DETECTED = "NEW_DEVICE_DETECTED"  # ha új device fingerprint / új böngésző
    CREDENTIAL_STUFFING_SUSPECTED = "CREDENTIAL_STUFFING_SUSPECTED"  # ha sok user / 1 IP / jellemző mintázat

    RATE_LIMITED = "RATE_LIMITED"  # általános rate limit (ha nem akarsz külön AUTH_* reason-t)
    ABUSE_DETECTED = "ABUSE_DETECTED"  # általános abuse flag (ha risk engine adja)

    SQLI_DETECTED = "SQLI_DETECTED"  # ha SQL injection mintát fogsz (WAF/app szinten)
    XSS_DETECTED = "XSS_DETECTED"  # ha XSS payload mintát fogsz
    CSRF_DETECTED = "CSRF_DETECTED"  # ha CSRF gyanú (referer/origin mismatch + token fail, stb.)
    CSRF_TOKEN_MISSING = "CSRF_TOKEN_MISSING"  # ha CSRF token hiányzik, pedig kell
    CSRF_TOKEN_INVALID = "CSRF_TOKEN_INVALID"  # ha CSRF token hibás
    PATH_TRAVERSAL_DETECTED = "PATH_TRAVERSAL_DETECTED"  # ../ jellegű támadásminták
    # ; | && jellegű injekció minták (ha van ilyen detektor)
    COMMAND_INJECTION_DETECTED = "COMMAND_INJECTION_DETECTED"
    # ha feltöltött fájlt blockolod (mime/size/extension)
    FILE_UPLOAD_BLOCKED = "FILE_UPLOAD_BLOCKED"
    MALICIOUS_FILE_DETECTED = "MALICIOUS_FILE_DETECTED"  # ha AV/scan alapján malware gyanú

    # ----------------------------
    # Permissions / Admin
    # ----------------------------
    INSUFFICIENT_PERMISSIONS = "INSUFFICIENT_PERMISSIONS"  # ha nincs jogosultság a művelethez
    # ha valaki szerepkört/jogot próbál kijátszani
    PRIVILEGE_ESCALATION_ATTEMPT = "PRIVILEGE_ESCALATION_ATTEMPT"

    ADMIN_ACTION = "ADMIN_ACTION"  # ha admin műveletet logolsz, de nincs külön ok
    ADMIN_LOCKED_ACCOUNT = "ADMIN_LOCKED_ACCOUNT"  # ha admin lockolta a fiókot
    ADMIN_UNLOCKED_ACCOUNT = "ADMIN_UNLOCKED_ACCOUNT"  # ha admin feloldotta
    ADMIN_ROLE_CHANGED = "ADMIN_ROLE_CHANGED"  # ha admin szerepet módosított
    ADMIN_PASSWORD_RESET = "ADMIN_PASSWORD_RESET"  # ha admin resetelte a jelszót
