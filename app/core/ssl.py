from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from datetime import datetime, timedelta, timezone
import ipaddress
import os
from .config import config
from .logger import logger


class SSLManager:
    """Önaláírt TLS tanúsítvány kezelése (generálás, lejárat-ellenőrzés).

    Attributes:
        ssl_enable (bool): Be van-e kapcsolva az SSL (``config.SSL``).
        key_path (str): A privát kulcs fájl elérési útja.
        cert_path (str): A tanúsítvány fájl elérési útja.
        auto_mode (bool): Automatikus generálás/rotáció (csak SSL esetén).
        country_name (str): A tanúsítvány országkódja (csak SSL esetén).
        organization_name (str): A tanúsítvány szervezetneve (csak SSL esetén).
        common_name (str): A tanúsítvány CN/DNS neve (csak SSL esetén).
        ipv4_address (str): Az SAN-ba kerülő IPv4 cím (csak SSL esetén).
        ipv6_address (str): Az SAN-ba kerülő IPv6 cím (csak SSL esetén).
    """

    def __init__(self) -> None:
        """Beolvassa az SSL beállításokat a konfigurációból.

        Returns:
            None
        """
        self.ssl_enable = config.SSL
        self.key_path = "/etc/worf/ssl/server.key"
        self.cert_path = "/etc/worf/ssl/server.crt"
        if self.ssl_enable:
            self.auto_mode = config.SSL_AUTO_MODE
            self.country_name = config.SSL_COUNTRY_NAME
            self.organization_name = config.SSL_ORGANIZATION_NAME
            self.common_name = config.SSL_COMMON_NAME
            if self.common_name == "localhost":
                self.ipv4_address = "127.0.0.1"
                self.ipv6_address = "::1"
            else:
                self.ipv4_address = config.SSL_IPv4_ADDRESS
                self.ipv6_address = config.SSL_IPv6_ADDRESS

    def ensure_certificate(self) -> tuple[str | None, str | None]:
        """Biztosítja, hogy érvényes kulcs és tanúsítvány álljon rendelkezésre.

        Automatikus módban hiány vagy lejárat esetén újat generál.

        Returns:
            tuple[str | None, str | None]: ``(kulcs_útvonal, tanúsítvány_útvonal)``,
            vagy ``(None, None)`` ha az SSL ki van kapcsolva.

        Raises:
            RuntimeError: Ha az SSL be van kapcsolva, a fájlok hiányoznak, és az
                ``SSL_AUTO_MODE`` ki van kapcsolva.
        """
        if not self.ssl_enable:
            return None, None

        if self.auto_mode:
            if self._is_cert_expired() or not os.path.exists(self.key_path) or not os.path.exists(self.cert_path):
                self._generate()
        else:
            if not os.path.exists(self.key_path) or not os.path.exists(self.cert_path):
                raise RuntimeError(
                    "SSL engedelyezve, de a tanusitvany fajlok nem leteznek, es az SSL_AUTO_MODE ki van kapcsolva. Helyezd el a kulcsfajlokat a megfelelo helyre, vagy kapcsold be az SSL_AUTO_MODE-ot.")

        return self.key_path, self.cert_path

    def _is_cert_expired(self) -> bool:
        """Megállapítja, hogy a meglévő tanúsítvány lejárt-e.

        Returns:
            bool: ``True`` ha lejárt vagy nem olvasható/értelmezhető.
        """
        try:
            with open(self.cert_path, "rb") as f:
                cert = x509.load_pem_x509_certificate(f.read())
            return cert.not_valid_after_utc < datetime.now(timezone.utc)
        except Exception as e:
            logger.warning(False, {"error_type": type(e).__name__, "error_message": str(e)}, "A tanúsítvány nem olvasható, lejártnak tekintjük.")
            return True

    def _generate(self) -> None:
        """Új RSA-2048 kulcsot és 365 napos önaláírt tanúsítványt ír a lemezre.

        Returns:
            None
        """
        os.makedirs(os.path.dirname(self.key_path), exist_ok=True)

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME, self.country_name),
                          x509.NameAttribute(NameOID.ORGANIZATION_NAME, self.organization_name),
                          x509.NameAttribute(NameOID.COMMON_NAME, self.common_name)])
        alt_names = x509.SubjectAlternativeName([
            x509.DNSName(self.common_name),
            x509.IPAddress(ipaddress.IPv4Address(self.ipv4_address)),
            x509.IPAddress(ipaddress.IPv6Address(self.ipv6_address)),
        ])
        cert = (x509.CertificateBuilder()
                .subject_name(name)
                .issuer_name(name)
                .public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(datetime.now(config.Timezone_OBJ) - timedelta(days=1))
                .not_valid_after(datetime.now(config.Timezone_OBJ) + timedelta(days=365))
                .add_extension(alt_names, critical=False)
                .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                .sign(key, hashes.SHA256()))
        with open(self.key_path, "wb") as f:
            f.write(key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption()
            ))
        with open(self.cert_path, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))
