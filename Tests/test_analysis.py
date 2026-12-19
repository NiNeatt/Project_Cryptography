import math

import numpy as np
import pytest
from PIL import Image

from bongkob import analysis, stego


@pytest.fixture
def cover(tmp_path):
    path = tmp_path / "cover.png"
    analysis.make_test_image(96).save(path)
    return path


def test_psnr_identical_is_infinite():
    a = np.full((10, 10, 3), 100, dtype=np.uint8)
    assert analysis.psnr(a, a.copy()) == math.inf


def test_psnr_known_value():
    a = np.full((10, 10, 3), 100, dtype=np.uint8)
    b = a + 1                      # every value off by 1 -> MSE = 1
    assert analysis.mse(a, b) == pytest.approx(1.0)
    assert analysis.psnr(a, b) == pytest.approx(48.1308, abs=1e-3)


def test_ssim_identical_is_one(cover):
    a = analysis.load_rgb(cover)
    assert analysis.ssim(a, a.copy()) == pytest.approx(1.0)


def test_compare_size_mismatch():
    a = np.zeros((20, 20, 3), dtype=np.uint8)
    b = np.zeros((30, 20, 3), dtype=np.uint8)
    with pytest.raises(stego.BongkobError):
        analysis.compare_arrays(a, b)


def test_entropy_extremes():
    flat = np.zeros((50, 50, 3), dtype=np.uint8)
    noise = np.random.default_rng(0).integers(0, 256, (200, 200, 3), dtype=np.uint8)
    assert analysis.entropy(flat) == 0
    assert analysis.entropy(noise) > 7.99


def test_histograms_count_every_pixel(cover):
    a = analysis.load_rgb(cover)
    for h in analysis.histograms(a):
        assert h.sum() == a.shape[0] * a.shape[1]


def test_lsb_hiding_is_nearly_invisible(cover):
    rows = analysis.quality_vs_rate(cover, rates=(0.1, 1.0))
    assert rows[0]["psnr"] > rows[1]["psnr"]        # more data = more change
    assert rows[1]["psnr"] > 48                     # even full capacity is fine
    assert rows[1]["max_diff"] == 1                 # LSB changes by 1 at most


def test_histogram_image_renders(cover):
    a = analysis.load_rgb(cover)
    img = analysis.histogram_image(a, a)
    assert isinstance(img, Image.Image) and img.width > 500


def test_capacity_info(cover):
    info = analysis.capacity_info(cover)
    assert info["capacity_bytes"] == (96 * 96 * 3) // 8 - stego.HEADER_SIZE
    assert info["max_message_bytes"] == info["capacity_bytes"] - 45


def test_all_security_checks_pass():
    # needs a bigger image so the Mode B entropy check is meaningful
    import tempfile, os
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "c.png")
        analysis.make_test_image(256).save(p)
        results = analysis.security_checks(p)
    failed = [r for r in results if not r["passed"]]
    assert not failed, failed
    assert len(results) >= 10
