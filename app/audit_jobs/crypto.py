"""Az audit IP-k védelme és a pecsétek aláírása. Az app is ezt használja."""
import hashlib
import hmac
import ipaddress
import os
from uuid import UUID

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_INFO = b"worf-audit-ip-v1"
# A kulcs minden üzenetnél új, ezért a rögzített nonce itt nem ismétlődik.
_NONCE = bytes(12)


def _raw_public(key: X25519PublicKey | Ed25519PublicKey) -> bytes:
    return key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def _box_key(shared: bytes, ephemeral: bytes, recipient: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=ephemeral + recipient, info=_INFO).derive(shared)


def seal_ip(public_hex: str, ip: str) -> bytes:
    """Sealed box: a nyilvános kulccsal titkosít, visszafejteni csak a privát kulccsal lehet."""
    recipient = X25519PublicKey.from_public_bytes(bytes.fromhex(public_hex))
    ephemeral = X25519PrivateKey.generate()
    ephemeral_public = _raw_public(ephemeral.public_key())
    key = _box_key(ephemeral.exchange(recipient), ephemeral_public, _raw_public(recipient))
    return ephemeral_public + ChaCha20Poly1305(key).encrypt(_NONCE, ip.encode(), None)


def open_ip(private_hex: str, sealed: bytes) -> str:
    private = X25519PrivateKey.from_private_bytes(bytes.fromhex(private_hex))
    ephemeral_public, ciphertext = sealed[:32], sealed[32:]
    shared = private.exchange(X25519PublicKey.from_public_bytes(ephemeral_public))
    key = _box_key(shared, ephemeral_public, _raw_public(private.public_key()))
    return ChaCha20Poly1305(key).decrypt(_NONCE, ciphertext, None).decode()


def ip_hmac(key_hex: str, ip: str) -> bytes:
    """Kereshető lenyomat: IPv4-nél a teljes cím, IPv6-nál a /64 előtag."""
    address = ipaddress.ip_address(ip)
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    prefix = 32 if address.version == 4 else 64
    network = ipaddress.ip_network(f"{address}/{prefix}", strict=False)
    return hmac.new(bytes.fromhex(key_hex), str(network).encode(), hashlib.sha256).digest()


def ip_commitment(event_id: UUID, subject_id: UUID | None, key_version: int,
                  hmac_value: bytes, sealed: bytes) -> bytes:
    """Ugyanaz a képlet, mint az `audit.ip_commitment()` SQL függvényben."""
    subject = subject_id.bytes if subject_id else bytes(16)
    return hashlib.sha256(event_id.bytes + subject + key_version.to_bytes(2, "big") + hmac_value + sealed).digest()


def sign(private_hex: str, message: bytes) -> bytes:
    return Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_hex)).sign(message)


def verify(public_hex: str, signature: bytes, message: bytes) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex)).verify(signature, message)
    except InvalidSignature:
        return False
    return True


def generate_keys() -> dict[str, str]:
    """Új telepítés kulcsai. Csak a kiírás helyén látszanak, sehova nem mentődnek."""
    def pair(private: X25519PrivateKey | Ed25519PrivateKey) -> tuple[str, str]:
        raw = private.private_bytes(
            serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        return raw.hex(), _raw_public(private.public_key()).hex()

    ip_private, ip_public = pair(X25519PrivateKey.generate())
    seal_private, seal_public = pair(Ed25519PrivateKey.generate())
    return {
        "AUDIT_IP_PUBLIC_KEY": ip_public, "AUDIT_IP_PRIVATE_KEY": ip_private,
        "AUDIT_IP_HMAC_KEY": os.urandom(32).hex(),
        "AUDIT_SEAL_KEY": seal_private, "AUDIT_SEAL_PUBLIC_KEY": seal_public,
    }


if __name__ == "__main__":
    for name, value in generate_keys().items():
        print(f"{name}={value}")
