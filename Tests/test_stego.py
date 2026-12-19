import numpy as np
import pytest
from PIL import Image

from bongkob import stego


@pytest.fixture
def cover(tmp_path):
    rng = np.random.default_rng(1)
    arr = rng.integers(0, 256, (100, 100, 3), dtype=np.uint8)
    path = tmp_path / "cover.png"
    Image.fromarray(arr, "RGB").save(path)
    return path


def test_roundtrip_text(cover, tmp_path):
    out = tmp_path / "stego.png"
    stego.hide_text(cover, "Meet me at 8 PM \u2713", out)
    assert stego.reveal_text(out) == "Meet me at 8 PM \u2713"


def test_roundtrip_bytes(cover, tmp_path):
    out = tmp_path / "stego.png"
    data = bytes(range(256))
    stego.embed(cover, data, out)
    assert stego.extract(out) == data


def test_image_changes_only_lsb(cover, tmp_path):
    out = tmp_path / "stego.png"
    stego.hide_text(cover, "hello", out)
    a = np.array(Image.open(cover).convert("RGB"), dtype=int)
    b = np.array(Image.open(out).convert("RGB"), dtype=int)
    assert np.abs(a - b).max() <= 1


def test_too_big(cover, tmp_path):
    cap = stego.capacity_bytes(cover)
    with pytest.raises(stego.BongkobError):
        stego.embed(cover, b"x" * (cap + 1), tmp_path / "o.png")
    stego.embed(cover, b"x" * cap, tmp_path / "o.png")  # exact fit works


def test_no_message(cover):
    with pytest.raises(stego.BongkobError):
        stego.extract(cover)


def test_jpeg_cover_is_accepted_and_output_is_png(tmp_path):
    rng = np.random.default_rng(3)
    arr = rng.integers(0, 256, (80, 80, 3), dtype=np.uint8)
    jpg = tmp_path / "cover.jpg"
    Image.fromarray(arr, "RGB").save(jpg, "JPEG", quality=90)
    out = tmp_path / "stego.png"
    stego.hide_text(jpg, "hello from a jpeg", out)
    assert Image.open(out).format == "PNG"
    assert stego.reveal_text(out) == "hello from a jpeg"
    assert stego.capacity_bytes(jpg) > 0


def test_jpeg_cannot_be_used_for_extraction(tmp_path):
    p = tmp_path / "a.jpg"
    Image.new("RGB", (50, 50), "white").save(p, "JPEG")
    with pytest.raises(stego.BongkobError):
        stego.extract(p)


def test_output_must_be_png(cover, tmp_path):
    with pytest.raises(stego.BongkobError):
        stego.embed(cover, b"x", tmp_path / "out.jpg")
