"""Detector (step 7): look for hidden data in an image.

Three checks:

1. Chi-square attack (Westfeld and Pfitzmann, 1999)
   Pixel values come in pairs (2k, 2k+1). LSB hiding with random data makes
   the two values of each pair equally common. We test this on a growing part
   of the image. A p-value near 1 means "this part looks like LSB-embedded
   data". Plain sequential LSB (first pixels in order) shows a clear step:
   high at the start, then a drop where the hidden data ends.

2. LSB plane view
   The least significant bits drawn as an image. Hidden data looks like pure
   noise, while clean areas of a photo often keep a little structure.

3. Bongkob signature check
   Our own header (magic bytes BKOB) sits in the first LSBs. A forensic tool
   can find it easily, which is a weakness (future work: hide the header too).

Limits (put these in the report): short messages cannot be found by the
chi-square test, and images whose histograms are already "pair balanced"
(some resized or heavily processed photos, or pure noise) can give false
alarms. The result is a hint, not proof.
"""
import io
import struct
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

from . import stego

STEPS = 40
MIN_VALUES = 20000      # need at least this many values for a fair test
MIN_FRACTION = 0.05     # and ignore the first few percent (too few samples)
MIN_PAIRS = 20          # and at least this many usable value pairs
LIKELY, SUSPICIOUS = 0.95, 0.5


@dataclass
class Detection:
    curve: list                 # [(fraction_scanned, p_value or None), ...]
    score: float                # highest p-value on the curve (0..1)
    verdict: str                # "likely" | "suspicious" | "none"
    estimated_fraction: float   # rough end of the hidden data (0 if none)
    estimated_bytes: int
    signature: bool             # Bongkob header found
    signature_bytes: int        # payload size from the header
    notes: list = field(default_factory=list)


def _p_embedded(hist):
    """P(this data looks LSB-embedded) from a 256-bin histogram."""
    from scipy.stats import chi2

    h0, h1 = hist[0::2].astype(np.float64), hist[1::2].astype(np.float64)
    expected = (h0 + h1) / 2
    ok = expected >= 5
    pairs = int(ok.sum())
    if pairs < MIN_PAIRS:
        return None
    stat = float((((h0[ok] - expected[ok]) ** 2) / expected[ok]).sum())
    return float(chi2.sf(stat, pairs - 1))


def chi_square_curve(arr, steps=STEPS):
    """p-value for the first 1/steps, 2/steps, ... of the pixel values.
    The values are read in the same order Bongkob writes them."""
    flat = arr.reshape(-1)
    total = flat.size
    hist = np.zeros(256, dtype=np.int64)
    curve, start = [], 0
    for i in range(1, steps + 1):
        end = total * i // steps
        hist += np.bincount(flat[start:end], minlength=256)
        start = end
        enough = end >= MIN_VALUES and i / steps >= MIN_FRACTION
        p = _p_embedded(hist) if enough else None
        curve.append((i / steps, p))
    return curve


def find_signature(arr):
    """Look for the Bongkob header in the first LSBs."""
    flat = arr.reshape(-1)
    if flat.size < stego.HEADER_SIZE * 8:
        return False, 0
    header = np.packbits(flat[: stego.HEADER_SIZE * 8] & 1).tobytes()
    if header[:4] != stego.MAGIC:
        return False, 0
    length = struct.unpack(">I", header[4:8])[0]
    if (stego.HEADER_SIZE + length) * 8 > flat.size:
        return False, 0
    return True, length


def lsb_plane(arr):
    """The least significant bit of every color value, as a PIL image."""
    return Image.fromarray(((arr & 1) * 255).astype(np.uint8), "RGB")


def detect_array(arr):
    curve = chi_square_curve(arr)
    valid = [p for _, p in curve if p is not None]
    score = max(valid) if valid else 0.0

    # rough end of the hidden data: last step (from the start) with p >= 0.5
    end_fraction = 0.0
    for frac, p in curve:
        if p is None or p < SUSPICIOUS:
            if p is None and end_fraction == 0.0:
                continue            # not enough data yet at the very start
            break
        end_fraction = frac
    est_bytes = int(end_fraction * arr.size / 8)

    sig, sig_bytes = find_signature(arr)
    if sig or score >= LIKELY:
        verdict = "likely"
    elif score >= SUSPICIOUS:
        verdict = "suspicious"
    else:
        verdict = "none"

    notes = []
    if not valid:
        notes.append("The image is too small or too flat for the chi-square test.")
    if verdict == "none":
        notes.append("A short message can still be hidden: the chi-square test "
                     "needs a few percent of the image to be filled.")
    if verdict != "none" and not sig:
        notes.append("Photos with already-balanced histograms and noise images "
                     "can cause false alarms. Treat this as a hint, not proof.")
    if sig:
        notes.append(f"Bongkob header found: a hidden payload of {sig_bytes} bytes "
                     "(the text itself is encrypted).")
    return Detection(curve, score, verdict,
                     end_fraction if verdict != "none" else 0.0,
                     est_bytes if verdict != "none" else 0,
                     sig, sig_bytes, notes)


def detect(path):
    """Scan an image file. Returns (Detection, lsb_plane_image)."""
    with Image.open(path) as im:
        fmt = im.format
        arr = np.array(im.convert("RGB"), dtype=np.uint8)
    result = detect_array(arr)
    if fmt == "JPEG":
        result.notes.append("This is a JPEG. LSB data cannot survive JPEG "
                            "compression, so this only checks the decoded pixels.")
    return result, lsb_plane(arr)


def verdict_text(d):
    if d.signature:
        return "Bongkob hidden data found"
    return {"likely": "Hidden data is likely",
            "suspicious": "Suspicious: maybe hidden data",
            "none": "No sign of LSB hiding"}[d.verdict]


def curve_image(detections, dark=True, size=(5.2, 2.7), bg=None):
    """Chi-square curve chart. detections = [(label, Detection), ...]."""
    from matplotlib.figure import Figure

    fg, bg0 = ("#e6e6e6", "#242424") if dark else ("black", "white")
    bg = bg or bg0
    fig = Figure(figsize=size, dpi=100, facecolor=bg)
    ax = fig.subplots()
    ax.set_facecolor(bg)
    colors = ["#5599ff", "#ff7755", "#55dd77", "#ddbb44", "#cc77dd"]
    for (label, d), color in zip(detections, colors):
        pts = [(f * 100, p) for f, p in d.curve if p is not None]
        if pts:
            ax.plot([x for x, _ in pts], [y for _, y in pts], "-", lw=1.8,
                    color=color, label=label)
    ax.axhline(LIKELY, color="#ff5555", lw=0.8, ls="--")
    ax.axhline(SUSPICIOUS, color="#ddbb44", lw=0.8, ls=":")
    ax.set_ylim(-0.03, 1.05)
    ax.set_xlabel("Part of the image scanned (%)", color=fg, fontsize=8)
    ax.set_ylabel("Chance of hidden data", color=fg, fontsize=8)
    ax.set_title("Chi-square test", color=fg, fontsize=9)
    ax.tick_params(colors=fg, labelsize=7)
    for sp in ax.spines.values():
        sp.set_color("#666")
    if len(detections) > 1:
        ax.legend(fontsize=7, facecolor=bg, labelcolor=fg, edgecolor="#666")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=bg)
    buf.seek(0)
    return Image.open(buf).convert("RGB")
