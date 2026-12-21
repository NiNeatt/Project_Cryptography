"""Analysis tools (step 5): image quality, histograms, entropy, timing,
and security checks. The numbers here are what you put in the report.

Quality metrics
    MSE   mean squared error (0 = identical)
    PSNR  peak signal-to-noise ratio in dB (higher = more similar)
    SSIM  structural similarity (1.0 = identical)
"""
import io
import math
import os
import tempfile
import time
from dataclasses import dataclass

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from . import crypto, imgcrypt, secure, stego
from .stego import BongkobError


# ------------------------------------------------------------------ basics
def load_rgb(path):
    return np.array(Image.open(path).convert("RGB"), dtype=np.uint8)


def mse(a, b):
    d = a.astype(np.float64) - b.astype(np.float64)
    return float(np.mean(d * d))


def psnr(a, b):
    m = mse(a, b)
    return math.inf if m == 0 else 10 * math.log10(255.0 ** 2 / m)


def ssim(a, b):
    from skimage.metrics import structural_similarity

    if min(a.shape[0], a.shape[1]) < 7:
        raise BongkobError("Image is too small for SSIM (minimum 7x7 pixels).")
    return float(structural_similarity(a, b, channel_axis=2, data_range=255))


def entropy(arr):
    """Shannon entropy in bits per byte (max 8.0 = perfectly random)."""
    counts = np.bincount(arr.ravel(), minlength=256).astype(np.float64)
    p = counts[counts > 0] / counts.sum()
    return float(-(p * np.log2(p)).sum())


def histograms(arr):
    """Three arrays of 256 counts: red, green, blue."""
    return [np.bincount(arr[:, :, c].ravel(), minlength=256) for c in range(3)]


@dataclass
class Comparison:
    mse: float
    psnr: float
    ssim: float
    changed_pct: float      # % of color values that are different
    max_diff: int           # biggest change of any single value
    entropy_a: float
    entropy_b: float


def compare_arrays(a, b):
    if a.shape != b.shape:
        raise BongkobError(
            f"Images must have the same size "
            f"(first: {a.shape[1]}x{a.shape[0]}, second: {b.shape[1]}x{b.shape[0]})."
        )
    diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
    return Comparison(
        mse=mse(a, b), psnr=psnr(a, b), ssim=ssim(a, b),
        changed_pct=float((diff > 0).mean() * 100),
        max_diff=int(diff.max()),
        entropy_a=entropy(a), entropy_b=entropy(b),
    )


def compare(path_a, path_b):
    return compare_arrays(load_rgb(path_a), load_rgb(path_b))


def psnr_verdict(value):
    if value == math.inf:
        return "Identical images."
    if value >= 50:
        return "Excellent: the change is invisible."
    if value >= 40:
        return "Very good: the change is practically invisible."
    if value >= 30:
        return "Fair: some change may be visible."
    return "Very different image (for example, an encrypted image)."


# ------------------------------------------------------------------ charts
def _style(dark, bg=None):
    fg, default = ("#e6e6e6", "#242424") if dark else ("black", "white")
    return fg, bg or default


def histogram_image(a, b, label_a="Original", label_b="Compared", dark=True,
                    bg=None):
    """Two RGB histograms side by side. Returns a PIL image."""
    from matplotlib.figure import Figure

    fg, bg = _style(dark, bg)
    fig = Figure(figsize=(8.4, 2.5), dpi=100, facecolor=bg)
    axes = fig.subplots(1, 2)
    for ax, arr, label in zip(axes, (a, b), (label_a, label_b)):
        ax.set_facecolor(bg)
        for h, color in zip(histograms(arr), ("#ff5555", "#55dd77", "#5599ff")):
            ax.fill_between(range(256), h, step="mid", alpha=0.45,
                            color=color, linewidth=0)
        ax.set_title(f"{label} (entropy {entropy(arr):.3f})", color=fg, fontsize=9)
        ax.tick_params(colors=fg, labelsize=7)
        ax.set_xlim(0, 255)
        for sp in ax.spines.values():
            sp.set_color("#666")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=bg)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def histogram_grid_image(items, dark=False, cols=None):
    """items = [(label, array), ...]. One histogram panel per item."""
    from matplotlib.figure import Figure

    fg, bg = _style(dark)
    cols = cols or len(items)
    rows = math.ceil(len(items) / cols)
    fig = Figure(figsize=(3.6 * cols, 2.6 * rows), dpi=100, facecolor=bg)
    axes = np.atleast_1d(fig.subplots(rows, cols)).ravel()
    for ax, (label, arr) in zip(axes, items):
        ax.set_facecolor(bg)
        for h, color in zip(histograms(arr), ("#e03030", "#20a040", "#3070e0")):
            ax.fill_between(range(256), h, step="mid", alpha=0.45,
                            color=color, linewidth=0)
        ax.set_title(f"{label}\nentropy {entropy(arr):.3f}", color=fg, fontsize=9)
        ax.tick_params(colors=fg, labelsize=7)
        ax.set_xlim(0, 255)
    for ax in axes[len(items):]:
        ax.axis("off")
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=bg)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def plot_quality_vs_rate(rows, out_path):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(6.4, 3.6), dpi=120)
    ax = fig.subplots()
    x = [r["rate"] * 100 for r in rows]
    ax.plot(x, [r["psnr"] for r in rows], "o-", color="#3070e0", label="PSNR (dB)")
    ax.set_xlabel("Message size (% of capacity)")
    ax.set_ylabel("PSNR (dB)", color="#3070e0")
    ax.grid(alpha=0.3)
    ax2 = ax.twinx()
    ax2.plot(x, [r["ssim"] for r in rows], "s--", color="#e07020", label="SSIM")
    ax2.set_ylabel("SSIM", color="#e07020")
    ax.set_title("Image quality after hiding a message")
    fig.tight_layout()
    fig.savefig(out_path)


def plot_timing(rows, out_path):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(6.4, 3.6), dpi=120)
    ax = fig.subplots()
    ops = [k for k in rows[0] if k not in ("size", "megapixels")]
    x = [r["megapixels"] for r in rows]
    for op in ops:
        ax.plot(x, [r[op] for r in rows], "o-", label=op)
    ax.set_xlabel("Image size (megapixels)")
    ax.set_ylabel("Time (seconds)")
    ax.set_title("Processing time")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out_path)


def side_by_side(items, out_path, tile=240):
    """items = [(label, image_path), ...] -> one comparison strip (PNG)."""
    from PIL import ImageDraw

    W = Image.new("RGB", (len(items) * (tile + 10) + 10, tile + 40), "white")
    d = ImageDraw.Draw(W)
    for i, (label, path) in enumerate(items):
        im = Image.open(path).convert("RGB")
        im.thumbnail((tile, tile), Image.NEAREST)
        x = 10 + i * (tile + 10)
        W.paste(im, (x, 30))
        d.text((x, 10), label, fill="black")
    W.save(out_path)


# ------------------------------------------------------------- experiments
def make_test_image(size, seed=1):
    """A smooth, photo-like image with grain (for timing tests)."""
    rng = np.random.default_rng(seed)
    n = size // 16 + 2
    small = rng.integers(0, 256, (n, n, 3), dtype=np.uint8)
    big = np.array(Image.fromarray(small).resize((size, size), Image.BICUBIC),
                   dtype=np.int16)
    big += rng.integers(-6, 7, big.shape, dtype=np.int16)
    return Image.fromarray(np.clip(big, 0, 255).astype(np.uint8), "RGB")


def capacity_info(cover_path):
    """Capacity numbers for the report."""
    cap = stego.capacity_bytes(cover_path)
    w, h = Image.open(cover_path).size
    return {
        "width": w, "height": h,
        "capacity_bytes": cap,
        "max_message_bytes": max(0, cap - crypto.MIN_BLOB),
        "overhead_bytes": stego.HEADER_SIZE + crypto.MIN_BLOB,
    }


def quality_vs_rate(cover_path, rates=(0.01, 0.1, 0.25, 0.5, 1.0)):
    """Hide random data (like ciphertext) at several sizes, measure quality."""
    cover = load_rgb(cover_path)
    cap = stego.capacity_bytes(cover_path)
    rows = []
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "s.png")
        for r in rates:
            n = max(1, int(cap * r))
            stego.embed(cover_path, os.urandom(n), out)
            c = compare_arrays(cover, load_rgb(out))
            rows.append({"rate": r, "bytes": n, "psnr": c.psnr, "ssim": c.ssim,
                         "changed_pct": c.changed_pct, "max_diff": c.max_diff})
    return rows


def kdf_time(repeat=3):
    """Seconds for one Argon2id key derivation (the slow, on-purpose part)."""
    salt = os.urandom(crypto.SALT_LEN)
    start = time.perf_counter()
    for _ in range(repeat):
        crypto.derive_key("benchmark", salt)
    return (time.perf_counter() - start) / repeat


def timing(sizes=(256, 512, 1024), repeat=1):
    """Seconds per operation for different image sizes (includes Argon2id)."""
    rows = []
    pw, text = "bench-password", "A" * 100
    for size in sizes:
        with tempfile.TemporaryDirectory() as d:
            p = lambda n: os.path.join(d, n)
            make_test_image(size).save(p("c.png"))
            secure.hide_secret(p("c.png"), text, pw, p("s.png"))
            imgcrypt.encrypt_file(p("c.png"), p("a.bkob"), pw)
            imgcrypt.scramble_image(p("c.png"), p("b.png"), pw)
            ops = {
                "Hide message": lambda: secure.hide_secret(p("c.png"), text, pw, p("s.png")),
                "Reveal message": lambda: secure.reveal_secret(p("s.png"), pw),
                "Encrypt (Mode A)": lambda: imgcrypt.encrypt_file(p("c.png"), p("a.bkob"), pw),
                "Decrypt (Mode A)": lambda: imgcrypt.decrypt_file(p("a.bkob"), p("a.png"), pw),
                "Encrypt (Mode B)": lambda: imgcrypt.scramble_image(p("c.png"), p("b.png"), pw),
                "Decrypt (Mode B)": lambda: imgcrypt.unscramble_image(p("b.png"), p("b_back.png"), pw),
            }
            row = {"size": f"{size}x{size}", "megapixels": size * size / 1e6}
            for name, fn in ops.items():
                start = time.perf_counter()
                for _ in range(repeat):
                    fn()
                row[name] = (time.perf_counter() - start) / repeat
            rows.append(row)
    return rows


def security_checks(cover_path):
    """Run the security tests and return a table: name, passed, detail."""
    results = []

    def add(name, passed, detail=""):
        results.append({"name": name, "passed": bool(passed), "detail": detail})

    def rejected(fn):
        try:
            fn()
        except BongkobError as e:
            return True, str(e)
        return False, "no error was raised"

    pw, msg = "correct horse", "Meet me at 8 PM"
    with tempfile.TemporaryDirectory() as d:
        p = lambda n: os.path.join(d, n)

        # --- hidden message (LSB + AES-GCM)
        secure.hide_secret(cover_path, msg, pw, p("s.png"))
        add("Hidden message: correct password recovers the message",
            secure.reveal_secret(p("s.png"), pw) == msg)
        add("Hidden message: wrong password is rejected",
            *rejected(lambda: secure.reveal_secret(p("s.png"), "wrong")))
        arr = load_rgb(p("s.png"))
        flat = arr.reshape(-1)
        flat[(stego.HEADER_SIZE + 1 + crypto.SALT_LEN + crypto.NONCE_LEN + 2) * 8] ^= 1
        Image.fromarray(arr, "RGB").save(p("t.png"))
        add("Hidden message: one changed bit is detected",
            *rejected(lambda: secure.reveal_secret(p("t.png"), pw)))
        secure.hide_secret(cover_path, msg, pw, p("s2.png"))
        add("Hidden message: same input gives different images (random salt/nonce)",
            load_rgb(p("s.png")).tobytes() != load_rgb(p("s2.png")).tobytes())

        # --- Mode A (AES-256-GCM on the file)
        imgcrypt.encrypt_file(cover_path, p("a.bkob"), pw)
        imgcrypt.decrypt_file(p("a.bkob"), p("a_back.png"), pw)
        with open(cover_path, "rb") as f1, open(p("a_back.png"), "rb") as f2:
            add("Mode A: decrypted file is identical, byte for byte",
                f1.read() == f2.read())
        add("Mode A: wrong password is rejected",
            *rejected(lambda: imgcrypt.decrypt_file(p("a.bkob"), p("x.png"), "wrong")))
        raw = bytearray(open(p("a.bkob"), "rb").read())
        raw[-1] ^= 1
        open(p("a_bad.bkob"), "wb").write(bytes(raw))
        add("Mode A: one changed byte is detected",
            *rejected(lambda: imgcrypt.decrypt_file(p("a_bad.bkob"), p("x.png"), pw)))

        # --- Mode B (pixel scramble + HMAC)
        imgcrypt.scramble_image(cover_path, p("b.png"), pw)
        imgcrypt.unscramble_image(p("b.png"), p("b_back.png"), pw)
        add("Mode B: decrypted pixels are identical",
            np.array_equal(load_rgb(cover_path), load_rgb(p("b_back.png"))))
        ent = entropy(load_rgb(p("b.png")))
        add("Mode B: output looks random (entropy above 7.9)", ent > 7.9,
            f"entropy {ent:.4f} bits/byte")
        add("Mode B: wrong password is rejected",
            *rejected(lambda: imgcrypt.unscramble_image(p("b.png"), p("x.png"), "wrong")))
        img = Image.open(p("b.png"))
        meta = PngInfo()
        meta.add_text(imgcrypt.META_KEY, img.text[imgcrypt.META_KEY])
        arr = np.array(img.convert("RGB"))
        arr[0, 0, 0] ^= 1
        Image.fromarray(arr, "RGB").save(p("b_bad.png"), pnginfo=meta)
        add("Mode B: one changed pixel value is detected",
            *rejected(lambda: imgcrypt.unscramble_image(p("b_bad.png"), p("x.png"), pw)))
    return results
