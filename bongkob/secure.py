"""Encrypt a message, then hide it in an image (and the reverse)."""
from . import crypto, stego


def hide_secret(cover_path, message: str, password: str, out_path):
    blob = crypto.encrypt(message.encode("utf-8"), password)
    stego.embed(cover_path, blob, out_path)


def reveal_secret(stego_path, password: str) -> str:
    blob = stego.extract(stego_path)
    return crypto.decrypt(blob, password).decode("utf-8")
