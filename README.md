# Bongkob

*Hide it. Protect it. Find it.*

Bongkob (បង្កប់, "hidden" in Khmer) is a desktop tool for image security. It runs
locally on your computer, with no website or server.

## Features
- **Encrypt/Decrypt imagess**
  - Mode A: the whole file with AES-256-GCM (not viewable, restored byte for byte)
  - Mode B: pixel scramble with AES-256-CTR + HMAC (a PNG that looks like noise)
  - ECB demo (insecure on purpose) to show why the cipher mode matters
- **Hide / Reaveal a secret message** in an image: AES-256-GCM first (key from the password
  with Argon2id), then LSB steganography. PNG, BMP and JPEG covers work, and the
  result is always saved as PNG.
- **Analysis**: Compare original image with a changed one: PSNR, SSIM, MSE, entropy and RGB histograms.
- **Detector**: chi-square attack, LSB plane view and a Bongkob header check.

## Install
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

## Use
```
python app.py                         # the desktop app
python cli.py --help                  # command line version
python analysis_report.py photo.png   # numbers and charts for a report
pytest                                # run all tests
build_exe.bat                         # make a Windows program (dist\Bongkob)
```

## Project layout
```
app.py                 desktop app (CustomTkinter)
cli.py                 command line
analysis_report.py     report generator
build_exe.bat          builds the Windows program
requirements.txt       packages to run the project
requirements-build.txt PyInstaller, only needed to build the exe
bongkob/
  stego.py             LSB hiding and reading
  crypto.py            Argon2id key + AES-256-GCM
  secure.py            encrypt + hide (and reverse)
  imgcrypt.py          image encryption (Mode A, Mode B, ECB demo)
  analysis.py          quality metrics, histograms, timing, security checks
  detect.py            hidden data detector
  share.py             hand-off to and from SecureChat
Tests/                 automated tests
```

## Known limits
- Bongkob hides data in the least significant bits of the pixels (spatial LSB). This data is destroyed by JPEG compression, resizing and screenshots, so the result is always saved as PNG and you should keep that PNG. A JPEG file can be used as the cover image, but it cannot be the stego output.
- JPEG can carry hidden data too, but with a different method: hiding in the quantized DCT coefficients (for example JSteg, F5 or OutGuess), which survive JPEG saving. Bongkob does not do this yet (see future work).
- The hidden data starts with a fixed header (BKOB), and the pixels are used in order from the start of the image, so a detector can find it. Random pixel order from the key and a hidden header are future work.
  test, and some clean photos can give false alarms.
- The detector is a hint, not proof. Short messages are missed by the chi-square test, and some clean photos can give false alarms.
- Mode B needs the PNG metadata, so resaving or screenshotting the image breaks it.
- The alpha (transparency) channel is dropped when hiding or scrambling.
- The alpha (transparency) channel is dropped when hiding or scrambling.

## Future work
Random pixel order from the key, a hidden header, hiding files and images, JPEG (DCT) steganography, RSA/ECC key exchange.
