from enum import Enum


class AccountSecurityLogsType(Enum):
    # ----------------------------
    # Types
    # ----------------------------
    INFO = "INFO"  # ártalmatlan, csak audit (pl. beállítás megnyitva)
    NOTICE = "NOTICE"  # fontosabb, de nem gyanús (pl. e-mail megerősítés elküldve)
    SUCCESS = "SUCCESS"  # sikeres biztonsági esemény (login oké, jelszó csere oké)
    WARNING = "WARNING"  # gyanús, de nem tiltunk (pl. sok sikertelen login)
    ERROR = "ERROR"  # rendszer/validációs hiba (pl. token ellenőrzés hiba)
    ALERT = "ALERT"  # komoly biztonsági gyanú (pl. új eszköz + új ország)
    CRITICAL = "CRITICAL"  # azonnali beavatkozás kéne
    BLOCK = "BLOCK"  # tiltás / akció végrehajtva
