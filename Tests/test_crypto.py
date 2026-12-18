import numpy as np
import pytest
from PIL import Image

from bongkob import crypto, secure, stego


def test_encrypt_decrypt_roundtrip():
    blob = crypto.encrypt(b"secret data", "pass123")
    assert crypto.decrypt(blob, "pass123") == b"secret data"


def test_wrong_password_fails():
    blob = crypto.encrypt(b"secret data", "pass123")
    with pytest.raises(stego.BongkobError):
        crypto.decrypt(blob, "wrong")


def test_tampered_ciphertext_fails():
    blob = bytearray(crypto.encrypt(b"secret data", "pass123"))
    blob[-1] ^= 1  # flip one bit in the tag
    with pytest.raises(stego.BongkobError):
        crypto.decrypt(bytes(blob), "pass123")


def test_tampered_header_fails():
    blob = bytearray(crypto.encrypt(b"secret data", "pass123"))
    blob[5] ^= 1  # change a salt byte -> different key
    with pytest.raises(stego.BongkobError):
        crypto.decrypt(bytes(blob), "pass123")


def test_random_salt_and_nonce():
    a = crypto.encrypt(b"same", "pw")
    b = crypto.encrypt(b"same", "pw")
    assert a != b


def test_empty_password_rejected():
    with pytest.raises(stego.BongkobError):
        crypto.encrypt(b"x", "")


def test_short_blob_rejected():
    with pytest.raises(stego.BongkobError):
        crypto.decrypt(b"abc", "pw")


@pytest.fixture
def cover(tmp_path):
    rng = np.random.default_rng(2)
    arr = rng.integers(0, 256, (100, 100, 3), dtype=np.uint8)
    path = tmp_path / "cover.png"
    Image.fromarray(arr, "RGB").save(path)
    return path


def test_hide_reveal_secret(cover, tmp_path):
    out = tmp_path / "stego.png"
    secure.hide_secret(cover, "Meet me at 8 PM \u2713", "pass123", out)
    assert secure.reveal_secret(out, "pass123") == "Meet me at 8 PM \u2713"


def test_reveal_wrong_password(cover, tmp_path):
    out = tmp_path / "stego.png"
    secure.hide_secret(cover, "hello", "pass123", out)
    with pytest.raises(stego.BongkobError):
        secure.reveal_secret(out, "nope")


def test_hidden_data_is_not_plain_text(cover, tmp_path):
    out = tmp_path / "stego.png"
    secure.hide_secret(cover, "hello world", "pass123", out)
    assert b"hello world" not in stego.extract(out)
