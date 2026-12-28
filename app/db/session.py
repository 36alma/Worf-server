from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from core import config, logger
from urllib.parse import urlparse, urlunparse


def _redact_db_url(url: str) -> str:
    parsed = urlparse(url)
    redacted = parsed._replace(netloc=parsed.netloc.split("@")[-1])
    return urlunparse(redacted)


class DB():
    def __init__(self) -> None:
        self.database_url: str
        if config.DB_TYPE == "mysql" or config.DB_TYPE == "mariadb":
            self.database_url = f"mysql+pymysql://{
                config.DB_USER}:{
                config.DB_PASS}@{
                config.DB_HOST}:{
                config.DB_PORT}/{
                    config.DB_NAME}"
        elif config.DB_TYPE == "postgresql":
            self.database_url = f"postgresql+psycopg2://{
                config.DB_USER}:{
                config.DB_PASS}@{
                config.DB_HOST}:{
                config.DB_PORT}/{
                    config.DB_NAME}"
        else:
            raise Exception("Nem támogatott adatbázis típus.")

    def main(self) -> None:
        logger.debug(True, {}, "Adatbázis kapcsolat létrehozva.")
        logger.debug(True, {}, f"Adatbázis URL: {_redact_db_url(self.database_url)}")


db = DB()
db.main()
engine = create_engine(db.database_url, echo=False, hide_parameters=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
