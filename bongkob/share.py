"""Hand-off between Bongkob and other apps (SecureChat).

Two directions:
  * Bongkob -> SecureChat: send_to_securechat(path) calls the small bridge
    file `send_to_securechat.py` (written on the SecureChat side). It must
    sit next to app.py (or next to Bongkob.exe) and offer:

        send(path: str) -> str      # returns a short message for the user
        # raises ConnectionRefusedError / FileNotFoundError if SecureChat
        # is not running

  * SecureChat -> Bongkob: SecureChat starts Bongkob with
        app.py --prepare FILE   (a file the user wants to protect and send)
        app.py --open FILE      (a file that was received)
    classify_file() decides which page opens for --open.
"""
import importlib
import os
import shutil
import sys
import time

import numpy as np
from PIL import Image

from . import detect, imgcrypt
from .stego import BongkobError

SENDABLE = (".png", ".bkob")        # only encrypted outputs are shared
OUTBOX_DAYS = 7                     # staged copies are deleted after a week
BRIDGE_MODULE = "send_to_securechat"


def app_dir():
    """Folder that holds app.py (or Bongkob.exe)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def outbox_dir():
    return os.path.join(os.path.expanduser("~"), ".bongkob", "outbox")


def stage_for_send(path):
    """Copy a result that is not saved yet to a stable folder, so SecureChat
    can still read it later (the temporary file is deleted when Bongkob
    closes). Staged files older than a week are removed."""
    folder = outbox_dir()
    os.makedirs(folder, exist_ok=True)
    now = time.time()
    for name in os.listdir(folder):
        old = os.path.join(folder, name)
        try:
            if now - os.path.getmtime(old) > OUTBOX_DAYS * 86400:
                os.remove(old)
        except OSError:
            pass
    base, ext = os.path.splitext(os.path.basename(str(path)))
    dest, n = os.path.join(folder, base + ext), 1
    while os.path.exists(dest):
        dest = os.path.join(folder, f"{base}_{n}{ext}")
        n += 1
    shutil.copy2(path, dest)
    return dest


def is_sendable(path):
    return os.path.splitext(str(path))[1].lower() in SENDABLE


def classify_file(path):
    """What is this file? One of:
    "file-encrypted"   Mode A file (.bkob)
    "pixel-encrypted"  Mode B image (noise PNG with Bongkob data)
    "stego"            image with a Bongkob hidden message
    "image"            some other image
    "unknown"          not an image and not a Bongkob file
    """
    path = str(path)
    try:
        with open(path, "rb") as f:
            if f.read(4) == imgcrypt.FILE_MAGIC:
                return "file-encrypted"
    except OSError:
        return "unknown"
    try:
        with Image.open(path) as im:
            if im.format == "PNG" and imgcrypt.META_KEY in getattr(im, "text", {}):
                return "pixel-encrypted"
            arr = np.array(im.convert("RGB"), dtype=np.uint8)
    except Exception:
        return "unknown"
    return "stego" if detect.find_signature(arr)[0] else "image"


def send_to_securechat(path):
    """Put a file in SecureChat's "Ready to send" bar. Returns a message."""
    path = os.path.abspath(str(path))
    if not os.path.isfile(path):
        raise BongkobError("The file to send was not found.")
    if not is_sendable(path):
        raise BongkobError("Only encrypted files (.png or .bkob) can be sent.")
    folder = app_dir()
    if folder not in sys.path:
        sys.path.insert(0, folder)
    try:
        bridge = importlib.import_module(BRIDGE_MODULE)
    except ImportError:
        raise BongkobError(
            "The SecureChat link is not set up. Put send_to_securechat.py "
            "next to app.py.") from None
    send = getattr(bridge, "send", None)
    if not callable(send):
        raise BongkobError("send_to_securechat.py has no send(path) function.")
    try:
        result = send(path)
    except (ConnectionRefusedError, FileNotFoundError, TimeoutError):
        raise BongkobError(
            "SecureChat is not open. Start SecureChat, then try again.") from None
    except BongkobError:
        raise
    except Exception as exc:
        raise BongkobError(f"SecureChat did not accept the file: {exc}") from None
    return str(result) if result else "Added to the Ready to send bar."
