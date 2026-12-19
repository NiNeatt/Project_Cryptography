# securechat_crypto.py

# Idea:
#   1. Every user makes a key pair (private key + public key) with X25519.
#   2. Two users swap public keys. Each one mixes their own private key
#      with the other public key and gets the SAME shared secret.
#   3. The shared secret is turned into an AES key.
#   4. Messages are locked with AES-256-GCM using that key.
# The server only sees public keys and locked data, so it cannot read anything.

import os
import hashlib
from cryptography.hazmat.primitives.asymmetric.x25519 import (
    X25519PrivateKey,
    X25519PublicKey,
)
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.exceptions import InvalidTag

NONCE_SIZE = 12


def make_keypair():
    # Make a new private key and its public key
    private_key = X25519PrivateKey.generate()
    public_key = private_key.public_key()
    return private_key, public_key


def public_key_to_hex(public_key):
    # Turn the public key into text so we can send it over the network
    raw_bytes = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return raw_bytes.hex()


def public_key_from_hex(hex_text):
    # Turn the text back into a public key
    raw_bytes = bytes.fromhex(hex_text)
    return X25519PublicKey.from_public_bytes(raw_bytes)


def make_shared_key(my_private_key, other_public_hex):
    # Mix private key with the other public key to get a shared secret
    other_public_key = public_key_from_hex(other_public_hex)
    shared_secret = my_private_key.exchange(other_public_key)

    # Turn the shared secret into 32-byte AES key
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"securechat v1",
    )
    aes_key = hkdf.derive(shared_secret)
    return aes_key


def encrypt_bytes(aes_key, data, extra_info):
    # Lock the data
    nonce = os.urandom(NONCE_SIZE)
    aes = AESGCM(aes_key)
    locked = aes.encrypt(nonce, data, extra_info.encode("utf-8"))
    return nonce, locked


def decrypt_bytes(aes_key, nonce, locked, extra_info):
    # Unlock the data. Returns None if the key is wrong or data was changed.
    aes = AESGCM(aes_key)
    try:
        data = aes.decrypt(nonce, locked, extra_info.encode("utf-8"))
    except InvalidTag:
        return None
    return data


def safety_number(public_hex_a, public_hex_b):
    keys = sorted([public_hex_a, public_hex_b])
    digest = hashlib.sha256((keys[0] + keys[1]).encode("utf-8")).hexdigest()
    short = digest[:20].upper()
    groups = []
    for i in range(0, 20, 4):
        groups.append(short[i:i + 4])
    return "-".join(groups)
