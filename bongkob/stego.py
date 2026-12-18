"""LSB steganography core (step 2, no encryption yet).

Hidden layout inside the image (one bit per RGB channel value):
    magic (4 bytes: BKOB) | length (4 bytes, big-endian) | data
"""
import struct

import numpy as np
from PIL import Image

MAGIC = b"BKOB"
HEADER_SIZE = 8  # 4 magic + 4 length
LOSSLESS_FORMATS = ("PNG", "BMP")


class BongkobError(Exception):
    """Any expected error (bad image, too big, no message, etc.)."""


def _load_cover(path):
    img = Image.open(path)
    if img.format not in LOSSLESS_FORMATS:
        raise BongkobError(
            f"{img.format} is lossy or unsupported. Use PNG or BMP, "
            "because JPEG compression destroys hidden bits."
        )
    return img.convert("RGB")  # note: alpha channel is dropped


def capacity_bytes(path):
    """Max message size (bytes) this image can hide."""
    img = _load_cover(path)
    w, h = img.size
    return (w * h * 3) // 8 - HEADER_SIZE


def embed(cover_path, data: bytes, out_path):
    """Hide `data` inside the cover image and save as PNG."""
    img = _load_cover(cover_path)
    arr = np.array(img, dtype=np.uint8)
    flat = arr.reshape(-1)

    payload = MAGIC + struct.pack(">I", len(data)) + data
    bits = np.unpackbits(np.frombuffer(payload, dtype=np.uint8))

    if bits.size > flat.size:
        raise BongkobError(
            f"Message too big: {len(data)} bytes, "
            f"capacity is {flat.size // 8 - HEADER_SIZE} bytes."
        )

    flat[: bits.size] = (flat[: bits.size] & 0xFE) | bits
    Image.fromarray(flat.reshape(arr.shape), "RGB").save(out_path, format="PNG")


def extract(stego_path) -> bytes:
    """Read hidden data back from a stego image."""
    flat = np.array(_load_cover(stego_path), dtype=np.uint8).reshape(-1)

    if flat.size < HEADER_SIZE * 8:
        raise BongkobError("Image is too small to contain a message.")

    header = np.packbits(flat[: HEADER_SIZE * 8] & 1).tobytes()
    if header[:4] != MAGIC:
        raise BongkobError("No Bongkob message found in this image.")

    length = struct.unpack(">I", header[4:8])[0]
    total_bits = (HEADER_SIZE + length) * 8
    if total_bits > flat.size:
        raise BongkobError("Header is corrupted (length is too large).")

    body_bits = flat[HEADER_SIZE * 8 : total_bits] & 1
    return np.packbits(body_bits).tobytes()


def hide_text(cover_path, text: str, out_path):
    embed(cover_path, text.encode("utf-8"), out_path)


def reveal_text(stego_path) -> str:
    return extract(stego_path).decode("utf-8")