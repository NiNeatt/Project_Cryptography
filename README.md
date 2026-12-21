# Bongkob

*Hide it. Protect it. Find it.*

Bongkob (បង្កប់, "hidden" in Khmer) is a desktop tool for image security. It runs
locally on your computer, with no website or server.

## Features
- **Encrypt images**
  - Mode A: the whole file with AES-256-GCM (not viewable, restored byte for byte)
  - Mode B: pixel scramble with AES-256-CTR + HMAC (a PNG that looks like noise)
  - ECB demo (insecure on purpose) to show why the cipher mode matters
- **Hide a secret message** in an image: AES-256-GCM first (key from the password
  with Argon2id), then LSB steganography. PNG, BMP and JPEG covers work, and the
  result is always saved as PNG.
- **Analysis**: PSNR, SSIM, MSE, entropy and RGB histograms.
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
bongkob/
  stego.py             LSB hiding and reading
  crypto.py            Argon2id key + AES-256-GCM
  secure.py            encrypt + hide (and reverse)
  imgcrypt.py          image encryption (Mode A, Mode B, ECB demo)
  analysis.py          quality metrics, histograms, timing, security checks
  detect.py            hidden data detector
tests/                 automated tests
```

## Known limits
- LSB data is destroyed by JPEG compression, resizing and screenshots. Keep the PNG.
- The hidden data starts with a fixed header, and the pixels are used in order,
  so a detector can find it. Random pixel order and a hidden header are future work.
- The detector is a hint, not proof: short messages are missed by the chi-square
  test, and some clean photos can give false alarms.
- Mode B needs the PNG metadata, so resaving the image breaks it.

## Future work
Random pixel order from the key, hiding files and images, JPEG (DCT) steganography,
RSA/ECC key exchange, drag and drop.
