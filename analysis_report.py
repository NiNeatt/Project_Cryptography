"""Make the numbers and charts for your report.

Usage:
    python analysis_report.py photo.png
    python analysis_report.py photo.png --out report --sizes 256 512 1024

Creates a folder (default: report/) with:
    summary.md            all tables (capacity, quality, entropy, timing, security)
    quality_vs_rate.png   PSNR and SSIM when hiding bigger messages
    histograms.png        original vs stego vs Mode B vs ECB
    compare_images.png    the images side by side
    timing.png            processing time for different image sizes
"""
import argparse
import os
import sys

import numpy as np

from bongkob import analysis, imgcrypt, secure
from bongkob.stego import BongkobError


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="cover image (a real photo works best)")
    ap.add_argument("--out", default="report")
    ap.add_argument("--sizes", type=int, nargs="+", default=[256, 512, 1024],
                    help="image sizes for the timing test")
    ap.add_argument("--repeat", type=int, default=1,
                    help="repeat each timing and average")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    out = lambda n: os.path.join(a.out, n)
    pw, msg = "report-password", "Meet me at 8 PM, behind the old library."

    print("1/5 capacity ...")
    cap = analysis.capacity_info(a.image)

    print("2/5 quality vs message size ...")
    qrows = analysis.quality_vs_rate(a.image)
    analysis.plot_quality_vs_rate(qrows, out("quality_vs_rate.png"))

    print("3/5 sample images, histograms, entropy ...")
    secure.hide_secret(a.image, msg, pw, out("sample_stego.png"))
    imgcrypt.scramble_image(a.image, out("sample_modeB.png"), pw)
    imgcrypt.ecb_demo(a.image, out("sample_ecb_INSECURE.png"))
    imgcrypt.encrypt_file(a.image, out("sample_modeA.bkob"), pw)
    original = analysis.load_rgb(a.image)
    stego_arr = analysis.load_rgb(out("sample_stego.png"))
    modeb_arr = analysis.load_rgb(out("sample_modeB.png"))
    ecb_arr = analysis.load_rgb(out("sample_ecb_INSECURE.png"))
    with open(out("sample_modeA.bkob"), "rb") as f:
        modea_entropy = analysis.entropy(np.frombuffer(f.read(), dtype=np.uint8))
    analysis.histogram_grid_image(
        [("Original", original), ("Stego (hidden message)", stego_arr),
         ("Mode B (AES-CTR)", modeb_arr), ("ECB (INSECURE)", ecb_arr)],
        dark=False).save(out("histograms.png"))
    analysis.side_by_side(
        [("Original", a.image), ("Stego", out("sample_stego.png")),
         ("Mode B", out("sample_modeB.png")), ("ECB (insecure)", out("sample_ecb_INSECURE.png"))],
        out("compare_images.png"))
    cmp_stego = analysis.compare_arrays(original, stego_arr)
    cmp_modeb = analysis.compare_arrays(original, modeb_arr)
    cmp_ecb = analysis.compare_arrays(original, ecb_arr)

    print("4/5 timing (this can take a minute) ...")
    trows = analysis.timing(tuple(a.sizes), repeat=a.repeat)
    analysis.plot_timing(trows, out("timing.png"))
    kdf = analysis.kdf_time()

    print("5/5 security checks ...")
    checks = analysis.security_checks(a.image)

    ops = [k for k in trows[0] if k not in ("size", "megapixels")]
    md = [
        "# Bongkob analysis report", "",
        f"Cover image: `{os.path.basename(a.image)}` "
        f"({cap['width']}x{cap['height']} pixels)", "",
        "## 1. Capacity", "",
        table(["Item", "Value"], [
            ["Max hidden bytes (LSB, 1 bit per color value)", cap["capacity_bytes"]],
            ["Max message size after encryption overhead", cap["max_message_bytes"]],
            ["Overhead (stego header + salt + nonce + tag)", f"{cap['overhead_bytes']} bytes"],
        ]), "",
        "## 2. Image quality after hiding data", "",
        table(["Message size", "Bytes", "PSNR (dB)", "SSIM", "Values changed", "Max change"],
              [[f"{r['rate']*100:g}% of capacity", r["bytes"], f"{r['psnr']:.2f}",
                f"{r['ssim']:.5f}", f"{r['changed_pct']:.2f}%", r["max_diff"]]
               for r in qrows]), "",
        "![quality](quality_vs_rate.png)", "",
        f"Typical message ({len(msg)} characters): PSNR {cmp_stego.psnr:.2f} dB, "
        f"SSIM {cmp_stego.ssim:.6f}. {analysis.psnr_verdict(cmp_stego.psnr)}", "",
        "## 3. Encryption: how random does the output look?", "",
        table(["Image", "Entropy (bits/byte, max 8)", "PSNR vs original (dB)", "SSIM vs original"], [
            ["Original", f"{cmp_stego.entropy_a:.4f}", "-", "-"],
            ["Stego image", f"{cmp_stego.entropy_b:.4f}", f"{cmp_stego.psnr:.2f}", f"{cmp_stego.ssim:.5f}"],
            ["Mode A file (.bkob)", f"{modea_entropy:.4f}", "not an image", "not an image"],
            ["Mode B (AES-CTR)", f"{cmp_modeb.entropy_b:.4f}", f"{cmp_modeb.psnr:.2f}", f"{cmp_modeb.ssim:.5f}"],
            ["ECB (insecure demo)", f"{cmp_ecb.entropy_b:.4f}", f"{cmp_ecb.psnr:.2f}", f"{cmp_ecb.ssim:.5f}"],
        ]), "",
        "![images](compare_images.png)", "", "![histograms](histograms.png)", "",
        "A good encryption gives a flat histogram and entropy close to 8. "
        "ECB changes the colors but keeps the picture shape visible.", "",
        "## 4. Processing time (seconds)", "",
        table(["Image size"] + ops,
              [[r["size"]] + [f"{r[o]:.3f}" for o in ops] for r in trows]), "",
        f"One Argon2id key derivation takes about {kdf:.3f} s. It is slow on purpose, "
        "to make password guessing expensive.", "", "![timing](timing.png)", "",
        "## 5. Security checks", "",
        table(["Test", "Result", "Detail"],
              [[c["name"], "PASS" if c["passed"] else "FAIL", c["detail"]] for c in checks]), "",
        "## 6. Known limits", "",
        "- LSB data is destroyed by JPEG compression, resizing, or screenshots.",
        "- Plain LSB (first pixels in order) can be found with statistical tests "
        "(chi-square, RS analysis). Step 7 adds a detector.",
        "- Mode B only works while the image stays a PNG with its metadata.",
    ]
    with open(out("summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    failed = [c["name"] for c in checks if not c["passed"]]
    print(f"\nDone. Open {out('summary.md')}")
    if failed:
        print("FAILED checks:", *failed, sep="\n  - ")
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except (BongkobError, FileNotFoundError) as e:
        print(f"Error: {e}")
        sys.exit(1)
