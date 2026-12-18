"""Image encryption (step 4).

Mode A, file encryption (the secure default)
    The whole image file is encrypted with AES-256-GCM (crypto.py).
    Output is NOT an image. Decrypting gives back the exact same file.
    Layout: BKEF | version | salt | nonce | ciphertext + tag

Mode B, pixel scramble (visual mode)
    Pixel bytes are XORed with an AES-256-CTR key stream. The result is a
    normal PNG that looks like random noise, so it can be shown on screen.
    Salt, nonce and an HMAC tag are saved in a PNG text chunk, so a wrong
    password or any changed pixel is detected.
    Note: it must stay a PNG. If the image is resaved, screenshotted or
    converted, the chunk is lost and it cannot be decrypted.

ecb_demo (INSECURE, teaching only)
    AES-ECB on pixels. The picture shape stays visible. Used in the report
    to show why the cipher mode matters.
"""
import base64
import hashlib
import hmac
import os
import struct

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from . import crypto
from .stego import BongkobError

FILE_MAGIC = b"BKEF"
META_KEY = "bongkob"
PIXEL_VERSION = 1
CTR_NONCE_LEN = 16
MAC_LEN = 32
HEADER_LEN = 1 + crypto.SALT_LEN + CTR_NONCE_LEN   # version + salt + nonce


# ---------------------------------------------------------------- Mode A
def encrypt_file(in_path, out_path, password):
    with open(in_path, "rb") as f:
        data = f.read()
    blob = crypto.encrypt(data, password)
    with open(out_path, "wb") as f:
        f.write(FILE_MAGIC + blob)


def decrypt_file(in_path, out_path, password):
    with open(in_path, "rb") as f:
        raw = f.read()
    if raw[:4] != FILE_MAGIC:
        raise BongkobError("This is not a Bongkob encrypted file.")
    data = crypto.decrypt(raw[4:], password)
    with open(out_path, "wb") as f:
        f.write(data)


# ---------------------------------------------------------------- Mode B
def _pixel_keys(password, salt):
    """One Argon2id key -> separate encryption key and MAC key."""
    key = crypto.derive_key(password, salt)
    okm = HKDF(
        algorithm=hashes.SHA256(), length=64, salt=None,
        info=b"bongkob pixel mode",
    ).derive(key)
    return okm[:32], okm[32:]


def _ctr_xor(enc_key, nonce, data):
    c = Cipher(algorithms.AES(enc_key), modes.CTR(nonce)).encryptor()
    return c.update(data) + c.finalize()


def _tag(mac_key, header, size, ciphertext):
    msg = header + struct.pack(">II", *size) + ciphertext
    return hmac.new(mac_key, msg, hashlib.sha256).digest()


def scramble_image(in_path, out_path, password):
    img = Image.open(in_path).convert("RGB")   # note: alpha is dropped
    salt = os.urandom(crypto.SALT_LEN)
    nonce = os.urandom(CTR_NONCE_LEN)
    enc_key, mac_key = _pixel_keys(password, salt)

    ciphertext = _ctr_xor(enc_key, nonce, img.tobytes())
    header = bytes([PIXEL_VERSION]) + salt + nonce
    tag = _tag(mac_key, header, img.size, ciphertext)

    meta = PngInfo()
    meta.add_text(META_KEY, base64.b64encode(header + tag).decode("ascii"))
    Image.frombytes("RGB", img.size, ciphertext).save(
        out_path, format="PNG", pnginfo=meta
    )


def unscramble_image(in_path, out_path, password):
    img = Image.open(in_path)
    text = getattr(img, "text", {}).get(META_KEY) if img.format == "PNG" else None
    if not text:
        raise BongkobError(
            "No Bongkob data found. The image was not made by Bongkob, "
            "or it was resaved or edited."
        )
    try:
        blob = base64.b64decode(text, validate=True)
    except ValueError:
        raise BongkobError("Bongkob data is corrupted.") from None
    if len(blob) != HEADER_LEN + MAC_LEN:
        raise BongkobError("Bongkob data is corrupted.")
    if blob[0] != PIXEL_VERSION:
        raise BongkobError(f"Unsupported format version: {blob[0]}.")

    header, tag = blob[:HEADER_LEN], blob[HEADER_LEN:]
    salt = header[1 : 1 + crypto.SALT_LEN]
    nonce = header[1 + crypto.SALT_LEN :]

    img = img.convert("RGB")
    ciphertext = img.tobytes()
    enc_key, mac_key = _pixel_keys(password, salt)
    if not hmac.compare_digest(tag, _tag(mac_key, header, img.size, ciphertext)):
        raise BongkobError("Wrong password, or the image was changed.")

    plain = _ctr_xor(enc_key, nonce, ciphertext)
    Image.frombytes("RGB", img.size, plain).save(out_path, format="PNG")


# ---------------------------------------------------------------- Demo
def ecb_demo(in_path, out_path):
    """INSECURE. Shows why ECB mode is bad: the image shape stays visible.
    The key is random and thrown away, so this cannot be decrypted."""
    img = Image.open(in_path).convert("RGB")
    raw = img.tobytes()
    n = len(raw) - len(raw) % 16
    enc = Cipher(algorithms.AES(os.urandom(32)), modes.ECB()).encryptor()
    ct = enc.update(raw[:n]) + enc.finalize() + raw[n:]
    Image.frombytes("RGB", img.size, ct).save(out_path, format="PNG")
