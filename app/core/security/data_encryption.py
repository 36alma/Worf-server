from core import config

class DataEncryption():
    def __init__(self) -> None:
        self.key = config.DATA_ENCRYPTION_KEY