import os

import numpy as np
import pytest
from PIL import Image
from skimage import data

from bongkob import detect, secure, stego


@pytest.fixture(scope="module")
def photo(tmp_path_factory):
    path = tmp_path_factory.mktemp("det") / "astronaut.png"
    Image.fromarray(data.astronaut()).save(path)     # a real photograph
    return path


def hide_random(cover, rate, out):
    n = max(1, int(stego.capacity_bytes(cover) * rate))
    stego.embed(cover, os.urandom(n), out)


def test_clean_photo_is_not_flagged(photo):
    d, _ = detect.detect(photo)
    assert d.verdict == "none"
    assert not d.signature
    assert d.score < detect.SUSPICIOUS


def test_30_percent_filled_image_is_detected(photo, tmp_path):
    out = tmp_path / "s.png"
    hide_random(photo, 0.30, out)
    d, _ = detect.detect(out)
    assert d.verdict == "likely"
    assert d.score >= detect.LIKELY
    assert 0.2 <= d.estimated_fraction <= 0.6      # rough end of hidden data


def test_full_image_is_detected_everywhere(photo, tmp_path):
    out = tmp_path / "s.png"
    hide_random(photo, 1.0, out)
    d, _ = detect.detect(out)
    ps = [p for _, p in d.curve if p is not None]
    assert d.verdict == "likely"
    assert min(ps) > 0.9
    assert d.estimated_fraction == pytest.approx(1.0)


def test_short_message_is_found_by_signature_not_by_chi_square(photo, tmp_path):
    out = tmp_path / "s.png"
    secure.hide_secret(photo, "Meet me at 8 PM", "pw123", out)
    d, _ = detect.detect(out)
    assert d.score < detect.SUSPICIOUS               # chi-square misses it
    assert d.signature and d.signature_bytes > 0     # the header gives it away
    assert d.verdict == "likely"
    assert detect.verdict_text(d) == "Bongkob hidden data found"


def test_no_signature_in_clean_image(photo):
    arr = np.array(Image.open(photo).convert("RGB"))
    assert detect.find_signature(arr) == (False, 0)


def test_lsb_plane_is_binary_image(photo):
    plane = detect.lsb_plane(np.array(Image.open(photo).convert("RGB")))
    vals = set(np.unique(np.array(plane)).tolist())
    assert vals <= {0, 255} and plane.size == (512, 512)


def test_tiny_image_does_not_crash(tmp_path):
    p = tmp_path / "tiny.png"
    Image.new("RGB", (8, 8), "white").save(p)
    d, _ = detect.detect(p)
    assert d.verdict == "none"
    assert any("too small" in n for n in d.notes)


def test_jpeg_gets_a_note(tmp_path):
    p = tmp_path / "a.jpg"
    Image.fromarray(data.astronaut()).save(p, "JPEG")
    d, _ = detect.detect(p)
    assert any("JPEG" in n for n in d.notes)


def test_curve_chart_renders(photo):
    d, _ = detect.detect(photo)
    img = detect.curve_image([("Clean", d)])
    assert img.width > 400
