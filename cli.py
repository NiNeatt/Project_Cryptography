"""Command line for Bongkob (for quick tests and demos).

Hide a secret message in an image:
    python cli.py capacity cover.png
    python cli.py hide cover.png "Meet me at 8 PM" stego.png
    python cli.py reveal stego.png

Encrypt an image:
    python cli.py encrypt photo.png photo.bkob              (Mode A, secure)
    python cli.py encrypt photo.png scrambled.png -m pixel  (Mode B, visual)
    python cli.py decrypt photo.bkob restored.png           (mode is auto-detected)
    python cli.py ecb-demo photo.png ecb.png                (insecure demo)

The password is asked safely (not shown). -p works too, but it can stay in
your shell history, so prefer the prompt.
"""
import argparse
import getpass
import sys

from bongkob import imgcrypt, secure, stego


def ask_password(given, confirm=False):
    if given:
        return given
    pw = getpass.getpass("Password: ")
    if confirm and pw != getpass.getpass("Repeat password: "):
        raise stego.BongkobError("Passwords do not match.")
    return pw


def detect_mode(path):
    with open(path, "rb") as f:
        return "file" if f.read(4) == imgcrypt.FILE_MAGIC else "pixel"


def main():
    p = argparse.ArgumentParser(prog="bongkob")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("capacity", help="show max message size")
    c.add_argument("image")

    h = sub.add_parser("hide", help="encrypt a message and hide it in an image")
    h.add_argument("cover")
    h.add_argument("message")
    h.add_argument("output")
    h.add_argument("-p", "--password")

    r = sub.add_parser("reveal", help="read and decrypt a hidden message")
    r.add_argument("image")
    r.add_argument("-p", "--password")

    e = sub.add_parser("encrypt", help="encrypt an image")
    e.add_argument("image")
    e.add_argument("output")
    e.add_argument("-m", "--mode", choices=["file", "pixel"], default="file")
    e.add_argument("-p", "--password")

    d = sub.add_parser("decrypt", help="decrypt an image (mode auto-detected)")
    d.add_argument("image")
    d.add_argument("output")
    d.add_argument("-p", "--password")

    x = sub.add_parser("ecb-demo", help="INSECURE ECB demo for the report")
    x.add_argument("image")
    x.add_argument("output")

    a = p.parse_args()
    try:
        if a.cmd == "capacity":
            print(f"Capacity: {stego.capacity_bytes(a.image)} bytes "
                  "(about 29 bytes are used by the encryption header)")
        elif a.cmd == "hide":
            pw = ask_password(a.password, confirm=not a.password)
            secure.hide_secret(a.cover, a.message, pw, a.output)
            print(f"Saved stego image: {a.output}")
        elif a.cmd == "reveal":
            print(secure.reveal_secret(a.image, ask_password(a.password)))
        elif a.cmd == "encrypt":
            pw = ask_password(a.password, confirm=not a.password)
            if a.mode == "file":
                imgcrypt.encrypt_file(a.image, a.output, pw)
            else:
                imgcrypt.scramble_image(a.image, a.output, pw)
            print(f"Saved encrypted file ({a.mode} mode): {a.output}")
        elif a.cmd == "decrypt":
            pw = ask_password(a.password)
            if detect_mode(a.image) == "file":
                imgcrypt.decrypt_file(a.image, a.output, pw)
            else:
                imgcrypt.unscramble_image(a.image, a.output, pw)
            print(f"Saved decrypted image: {a.output}")
        elif a.cmd == "ecb-demo":
            imgcrypt.ecb_demo(a.image, a.output)
            print(f"Saved INSECURE ECB demo: {a.output}")
    except stego.BongkobError as err:
        print(f"Error: {err}")
        sys.exit(1)
    except FileNotFoundError as err:
        print(f"Error: file not found: {err.filename}")
        sys.exit(1)


if __name__ == "__main__":
    main()
