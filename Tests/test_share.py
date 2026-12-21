import os
import sys

import pytest
from PIL import Image
from skimage import data

from bongkob import imgcrypt, secure, share, stego


@pytest.fixture
def photo(tmp_path):
    p = tmp_path / "photo.png"
    Image.fromarray(data.astronaut()).save(p)
    return p


def test_classify_all_kinds(photo, tmp_path):
    enc, scr, hid = tmp_path / "a.bkob", tmp_path / "b.png", tmp_path / "c.png"
    imgcrypt.encrypt_file(photo, enc, "pw")
    imgcrypt.scramble_image(photo, scr, "pw")
    secure.hide_secret(photo, "hello", "pw", hid)
    assert share.classify_file(enc) == "file-encrypted"
    assert share.classify_file(scr) == "pixel-encrypted"
    assert share.classify_file(hid) == "stego"
    assert share.classify_file(photo) == "image"
    txt = tmp_path / "x.txt"
    txt.write_text("hello")
    assert share.classify_file(txt) == "unknown"
    assert share.classify_file(tmp_path / "missing.png") == "unknown"


def test_only_encrypted_outputs_are_sendable():
    assert share.is_sendable("a.bkob") and share.is_sendable("B.PNG")
    assert not share.is_sendable("a.jpg") and not share.is_sendable("a.txt")


@pytest.fixture
def fake_bridge(tmp_path, monkeypatch):
    """Put a fake send_to_securechat.py on the path."""
    def make(source):
        (tmp_path / "send_to_securechat.py").write_text(source)
        monkeypatch.syspath_prepend(str(tmp_path))
        sys.modules.pop("send_to_securechat", None)
    yield make
    sys.modules.pop("send_to_securechat", None)


def test_send_works(photo, tmp_path, fake_bridge):
    fake_bridge("def send(path):\n    return 'queued ' + path.split('/')[-1].split(chr(92))[-1]\n")
    out = tmp_path / "s.png"
    secure.hide_secret(photo, "hi", "pw", out)
    assert share.send_to_securechat(out) == "queued s.png"


def test_send_chat_not_running(photo, tmp_path, fake_bridge):
    fake_bridge("def send(path):\n    raise ConnectionRefusedError()\n")
    out = tmp_path / "s.png"
    secure.hide_secret(photo, "hi", "pw", out)
    with pytest.raises(stego.BongkobError, match="not open"):
        share.send_to_securechat(out)


def test_send_bridge_missing(photo, tmp_path, monkeypatch):
    sys.modules.pop("send_to_securechat", None)
    monkeypatch.setattr(share, "app_dir", lambda: str(tmp_path / "nowhere"))
    out = tmp_path / "s.png"
    secure.hide_secret(photo, "hi", "pw", out)
    with pytest.raises(stego.BongkobError, match="not set up"):
        share.send_to_securechat(out)


def test_send_refuses_missing_and_plain_files(tmp_path):
    with pytest.raises(stego.BongkobError, match="not found"):
        share.send_to_securechat(tmp_path / "missing.png")
    txt = tmp_path / "a.txt"
    txt.write_text("x")
    with pytest.raises(stego.BongkobError, match="Only encrypted"):
        share.send_to_securechat(txt)


def test_stage_for_send_copies_and_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setattr(share, "outbox_dir", lambda: str(tmp_path / "outbox"))
    src = tmp_path / "result.bkob"
    src.write_bytes(b"data")
    a = share.stage_for_send(src)
    b = share.stage_for_send(src)
    assert a != b and open(a, "rb").read() == b"data" == open(b, "rb").read()
    src.unlink()                                  # the temp file may disappear
    assert os.path.isfile(a)


def test_stage_for_send_removes_old_files(tmp_path, monkeypatch):
    box = tmp_path / "outbox"
    box.mkdir()
    monkeypatch.setattr(share, "outbox_dir", lambda: str(box))
    old = box / "old.png"
    old.write_bytes(b"x")
    ancient = os.path.getmtime(old) - 30 * 86400
    os.utime(old, (ancient, ancient))
    src = tmp_path / "new.png"
    src.write_bytes(b"y")
    share.stage_for_send(src)
    assert not old.exists()
