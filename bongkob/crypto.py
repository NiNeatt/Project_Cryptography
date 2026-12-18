"""Crypto core (step 3): password -> key (Argon2id), then AES-256-GCM.

Encrypted blob layout:
    version (1) | salt (16) | nonce (12) | ciphertext + GCM tag

The version byte is also used as GCM "associated data", so changing it
makes decryption fail. A new random salt and nonce are made every time.
"""
import os

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .stego import BongkobError

VERSION = 1
SALT_LEN = 16
NONCE_LEN = 12
KEY_LEN = 32          # 32 bytes = AES-256
TAG_LEN = 16
MIN_BLOB = 1 + SALT_LEN + NONCE_LEN + TAG_LEN

# Argon2id settings (OWASP-style: memory-hard, so guessing is slow)
ARGON_TIME = 3
ARGON_MEMORY_KIB = 64 * 1024   # 64 MiB
ARGON_PARALLELISM = 4


def derive_key(password: str, salt: bytes) -> bytes:
    """Turn a password + salt into a 32-byte key with Argon2id."""
    if not password:
        raise BongkobError("Password cannot be empty.")
    return hash_secret_raw(
        secret=password.encode("utf-8"),
        salt=salt,
        time_cost=ARGON_TIME,
        memory_cost=ARGON_MEMORY_KIB,
        parallelism=ARGON_PARALLELISM,
        hash_len=KEY_LEN,
        type=Type.ID,
    )


def encrypt(plaintext: bytes, password: str) -> bytes:
    """Encrypt bytes with a password. Returns the blob described above."""
    salt = os.urandom(SALT_LEN)
    nonce = os.urandom(NONCE_LEN)
    version = bytes([VERSION])
    key = derive_key(password, salt)
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, version)
    return version + salt + nonce + ciphertext


def decrypt(blob: bytes, password: str) -> bytes:
    """Decrypt a blob. Fails on a wrong password or any changed byte."""
    if len(blob) < MIN_BLOB:
        raise BongkobError("Data is too short or corrupted.")
    version = blob[:1]
    if version[0] != VERSION:
        raise BongkobError(f"Unsupported format version: {version[0]}.")
    salt = blob[1 : 1 + SALT_LEN]
    nonce = blob[1 + SALT_LEN : 1 + SALT_LEN + NONCE_LEN]
    ciphertext = blob[1 + SALT_LEN + NONCE_LEN :]
    key = derive_key(password, salt)
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, version)
    except InvalidTag:
        raise BongkobError("Wrong password, or the data was changed.") from None
