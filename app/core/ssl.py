from copyreg import add_extension
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from datetime import datetime, timedelta
import ipaddress
from app.core.config import config


class SSLManager:
    def __init__(self) -> None:
        self.ssl_enable = config.SSL
        if self.ssl_enable:
            self.country_name = config.SSL_COUNTRY_NAME
            self.organization_name = config.SSL_ORGANIZATION_NAME
            self.common_name = config.SSL_COMMON_NAME
        if self.common_name == "localhost":
            self.ipv4_address = "127.0.0.1"
            self.ipv6_address = "::1"
        elif self.common_name != "localhost":
            self.ipv4_address = config.SSL_IPv4_ADDRESS
            self.ipv6_address = config.SSL_IPv6_ADDRESS
    def generate_self_signed_cert(self):
        if not self.ssl_enable:
            return None, None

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
                .not_valid_before(datetime.now(config.Timezone_OBJ)- timedelta(days=1))
                .not_valid_after(datetime.now(config.Timezone_OBJ) + timedelta(days=365))
                .add_extension(alt_names, critical=False)
                .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                .sign(key, hashes.SHA256()))
        with open("/etc/worf/ssl/server.key", "wb") as f:
            f.write(key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption()
            ))
        with open("/etc/worf/ssl/server.crt", "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))
               