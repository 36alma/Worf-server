from typing import Literal
from conf.default.link import DefaultLinkRolePermissionConfig
from conf.default.permission import DefaultPermissionConfig
from conf.default.role import DefaultRoleConfig
from core import config, ConfigError

class LoadDefaultConfig():
    """
    Alapértelmezett jogosultság/role/link konfigurációk betöltése vagy frissítése.

    Meghívás:
        ```python
        from conf.default import LoadDefaultConfig

        ok = LoadDefaultConfig()()
        ```

    Visszatérés:
        - `True`, ha a `config.LOAD_DEFAULT_CONFIG` engedélyezett és a frissítések lefutnak.
        - `None`, ha kivétel dobódik.

    Raise:
        - `ConfigError`: ha a `LOAD_DEFAULT_CONFIG` ki van kapcsolva.
    """
    def __call__(self) -> Literal[True]|None:
        if config.LOAD_DEFAULT_CONFIG:
            DefaultPermissionConfig().upgrade()
            DefaultRoleConfig().upgrade()
            DefaultLinkRolePermissionConfig().upgrade()
            return True
        raise ConfigError(
            ip=False,
            message="A LOAD_DEFAULT_CONFIG ki van kapcsolva, ezért az alapértelmezett konfiguráció betöltése/frissítése nem fut le.",
        )
