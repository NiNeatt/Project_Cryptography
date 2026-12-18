import math
from collections import Counter

import numpy as np
import pytest
from PIL import Image, UnidentifiedImageError

from bongkob import imgcrypt, stego


def entropy(data: bytes) -> float:
    counts = Counter(data)
    n = len(data)
    return -sum(c / n * math.log2(c / n) for c in counts.values())


@pytest.fixture
def photo(tmp_path):
    """A picture with structure: gradient background + solid square."""
    arr = np.zeros((128, 128, 3), dtype=np.uint8)
    arr[:, :, 0] = np.linspace(0, 255, 128, dtype=np.uint8)[None, :]
    arr[:, :, 1] = np.linspace(255, 0, 128, dtype=np.uint8)[:, None]
    arr[40:90, 40:90] = (200, 30, 30)
    path = tmp_path / "photo.png"
    Image.fromarray(arr, "RGB").save(path)
    return path


# ------------------------------------------------------------- Mode A
def test_file_roundtrip_exact_bytes(photo, tmp_path):
    enc, dec = tmp_path / "p.bkob", tmp_path / "back.png"
    imgcrypt.encrypt_file(photo, enc, "pw123")
    imgcrypt.decrypt_file(enc, dec, "pw123")
    assert dec.read_bytes() == photo.read_bytes()


def test_file_output_is_not_an_image(photo, tmp_path):
    enc = tmp_path / "p.bkob"
    imgcrypt.encrypt_file(photo, enc, "pw123")
    with pytest.raises(UnidentifiedImageError):
        Image.open(enc)


def test_file_wrong_password(photo, tmp_path):
    enc = tmp_path / "p.bkob"
    imgcrypt.encrypt_file(photo, enc, "pw123")
    with pytest.raises(stego.BongkobError):
        imgcrypt.decrypt_file(enc, tmp_path / "x.png", "wrong")


def test_file_tampered(photo, tmp_path):
    enc = tmp_path / "p.bkob"
    imgcrypt.encrypt_file(photo, enc, "pw123")
    raw = bytearray(enc.read_bytes())
    raw[-1] ^= 1
    enc.write_bytes(bytes(raw))
    with pytest.raises(stego.BongkobError):
        imgcrypt.decrypt_file(enc, tmp_path / "x.png", "pw123")


def test_file_not_bongkob(photo, tmp_path):
    with pytest.raises(stego.BongkobError):
        imgcrypt.decrypt_file(photo, tmp_path / "x.png", "pw123")


# ------------------------------------------------------------- Mode B
def test_pixel_roundtrip(photo, tmp_path):
    scr, back = tmp_path / "scr.png", tmp_path / "back.png"
    imgcrypt.scramble_image(photo, scr, "pw123")
    imgcrypt.unscramble_image(scr, back, "pw123")
    a = np.array(Image.open(photo).convert("RGB"))
    b = np.array(Image.open(back).convert("RGB"))
    assert np.array_equal(a, b)


def test_pixel_output_looks_random(photo, tmp_path):
    scr = tmp_path / "scr.png"
    imgcrypt.scramble_image(photo, scr, "pw123")
    out = Image.open(scr)
    assert out.format == "PNG"
    assert out.size == (128, 128)
    original = Image.open(photo).convert("RGB").tobytes()
    assert entropy(original) < 6           # structured picture
    assert entropy(out.convert("RGB").tobytes()) > 7.9   # looks like noise


def test_pixel_wrong_password(photo, tmp_path):
    scr = tmp_path / "scr.png"
    imgcrypt.scramble_image(photo, scr, "pw123")
    with pytest.raises(stego.BongkobError):
        imgcrypt.unscramble_image(scr, tmp_path / "x.png", "wrong")


def test_pixel_tampered_pixel(photo, tmp_path):
    scr = tmp_path / "scr.png"
    imgcrypt.scramble_image(photo, scr, "pw123")
    img = Image.open(scr)
    meta_text = img.text["bongkob"]
    arr = np.array(img.convert("RGB"))
    arr[0, 0, 0] ^= 1
    from PIL.PngImagePlugin import PngInfo
    meta = PngInfo()
    meta.add_text("bongkob", meta_text)
    bad = tmp_path / "bad.png"
    Image.fromarray(arr, "RGB").save(bad, pnginfo=meta)
    with pytest.raises(stego.BongkobError):
        imgcrypt.unscramble_image(bad, tmp_path / "x.png", "pw123")


def test_pixel_resaved_image_loses_data(photo, tmp_path):
    scr, resaved = tmp_path / "scr.png", tmp_path / "re.png"
    imgcrypt.scramble_image(photo, scr, "pw123")
    Image.open(scr).convert("RGB").save(resaved)   # no pnginfo -> chunk lost
    with pytest.raises(stego.BongkobError):
        imgcrypt.unscramble_image(resaved, tmp_path / "x.png", "pw123")


def test_pixel_random_each_time(photo, tmp_path):
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    imgcrypt.scramble_image(photo, a, "pw123")
    imgcrypt.scramble_image(photo, b, "pw123")
    assert Image.open(a).tobytes() != Image.open(b).tobytes()


# ------------------------------------------------------------- ECB demo
def _unique_blocks(img_path):
    raw = Image.open(img_path).convert("RGB").tobytes()
    return len({raw[i : i + 16] for i in range(0, len(raw) - 15, 16)})


def test_ecb_leaks_structure_but_pixel_mode_does_not(tmp_path):
    flat = tmp_path / "flat.png"
    Image.new("RGB", (64, 64), (255, 255, 255)).save(flat)  # one solid color
    ecb, scr = tmp_path / "ecb.png", tmp_path / "scr.png"
    imgcrypt.ecb_demo(flat, ecb)
    imgcrypt.scramble_image(flat, scr, "pw123")
    assert _unique_blocks(ecb) == 1        # ECB: every block is identical
    assert _unique_blocks(scr) > 700       # CTR: every block is different
