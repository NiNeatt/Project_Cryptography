"""Bongkob desktop app (CustomTkinter), purple theme.

Run:  python app.py

This file is only the UI. All the real work is done by the core in the
`bongkob` package (stego.py, crypto.py, secure.py, imgcrypt.py, ...).

Drag and drop needs one extra library:  pip install tkinterdnd2
Without it the app still works: you just click the box to choose a file.
"""
import atexit
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import filedialog
from tkinter import font as tkfont

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk, UnidentifiedImageError

from bongkob import analysis, crypto, detect, imgcrypt, secure, share, stego

try:                                   # optional: drag and drop
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except Exception:                      # not installed: click to upload only
    HAS_DND = False

# ----------------------------------------------------------------- theme
BG = "#0c0914"            # window
SIDEBAR = "#100c1b"
CARD = "#171122"          # cards
ZONE = "#120d1d"          # drop zone inside a card
INPUT = "#1d1630"         # entries, text boxes, segmented background
BORDER = "#2b2142"
BORDER_DASH = "#4a3a78"
ACCENT = "#7c3aed"
ACCENT_HOVER = "#8b5cf6"
ACCENT_TEXT = "#b794f6"
ACTIVE_BG = "#241a3f"
HOVER_BG = "#1a1330"
TEXT = "#f1ecff"
MUTED = "#8f84ab"
OK, ERR, WARN = "#4ade80", "#f87171", "#fbbf24"
INFO = MUTED
IS_DARK = True

# Light theme (same purple identity). apply_palette() swaps the colors above.
PALETTES = {
    "dark": dict(BG=BG, SIDEBAR=SIDEBAR, CARD=CARD, ZONE=ZONE, INPUT=INPUT,
                 BORDER=BORDER, BORDER_DASH=BORDER_DASH, ACCENT=ACCENT,
                 ACCENT_HOVER=ACCENT_HOVER, ACCENT_TEXT=ACCENT_TEXT,
                 ACTIVE_BG=ACTIVE_BG, HOVER_BG=HOVER_BG, TEXT=TEXT, MUTED=MUTED,
                 OK=OK, ERR=ERR, WARN=WARN,
                 OK_TINT="#10261a", ERR_TINT="#2a1316"),
    "light": dict(BG="#f6f3ff", SIDEBAR="#ece6fb", CARD="#ffffff", ZONE="#f7f3ff",
                  INPUT="#efe9fb", BORDER="#ddd3f3", BORDER_DASH="#b9a5ea",
                  ACCENT="#7c3aed", ACCENT_HOVER="#6d28d9", ACCENT_TEXT="#6d28d9",
                  ACTIVE_BG="#e2d6fb", HOVER_BG="#e9e0fa", TEXT="#1c1530",
                  MUTED="#6b6285", OK="#15803d", ERR="#dc2626", WARN="#b45309",
                  OK_TINT="#e6f7ec", ERR_TINT="#fdeaea"),
}
OK_TINT, ERR_TINT = PALETTES["dark"]["OK_TINT"], PALETTES["dark"]["ERR_TINT"]
SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".bongkob_settings.json")


def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(**values):
    try:
        data = load_settings()
        data.update(values)
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass                         # settings are optional


def apply_palette(name):
    """Switch the module colors. Widgets read them when they are built."""
    global IS_DARK, INFO
    globals().update(PALETTES[name])
    IS_DARK = name == "dark"
    INFO = MUTED
    _ICONS.clear()


IMAGE_TYPES = [("Images", "*.png *.jpg *.jpeg *.bmp *.webp"), ("All files", "*.*")]
EXT_BY_FORMAT = {"PNG": ".png", "JPEG": ".jpg", "BMP": ".bmp",
                 "WEBP": ".webp", "GIF": ".gif"}
SAME_EXT = {"JPEG": (".jpg", ".jpeg")}
RESAMPLE = getattr(Image, "Resampling", Image)


# ----------------------------------------------------------------- icons
# Simple line icons drawn with Pillow (no icon files needed).
def _draw_icon(name, color, px=96):
    K, W = 4, 96                       # draw 4x bigger, then shrink (smooth)
    im = Image.new("RGBA", (W * K, W * K), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    sw = 7 * K                         # stroke width

    def s(pts):
        return [(x * K, y * K) for x, y in pts]

    def line(pts, w=sw):
        p = s(pts)
        d.line(p, fill=color, width=w, joint="curve")
        r = w / 2
        for x, y in p:
            d.ellipse((x - r, y - r, x + r, y + r), fill=color)

    def box(x1, y1, x2, y2, r, fill=False):
        d.rounded_rectangle((x1 * K, y1 * K, x2 * K, y2 * K), r * K,
                            outline=None if fill else color,
                            fill=color if fill else None, width=sw)

    def dot(x, y, r):
        d.ellipse(((x - r) * K, (y - r) * K, (x + r) * K, (y + r) * K), fill=color)

    def eye():
        # two arcs make an eye shape (lens)
        d.arc(((48 - 50.5) * K, (76 - 50.5) * K,
               (48 + 50.5) * K, (76 + 50.5) * K),
              213.7, 326.3, fill=color, width=sw)
        d.arc(((48 - 50.5) * K, (20 - 50.5) * K,
               (48 + 50.5) * K, (20 + 50.5) * K),
              33.7, 146.3, fill=color, width=sw)
        dot(48, 48, 11)

    if name == "lock":
        box(22, 44, 74, 84, 10)
        d.arc((32 * K, 16 * K, 64 * K, 48 * K), 180, 360, fill=color, width=sw)
        line([(32, 32), (32, 44)])
        line([(64, 32), (64, 44)])
        dot(48, 62, 5)
    elif name == "eye":
        eye()
    elif name == "eye-off":
        eye()
        line([(16, 86), (80, 10)])
    elif name == "chart":
        box(16, 52, 32, 84, 4, fill=True)
        box(40, 32, 56, 84, 4, fill=True)
        box(64, 14, 80, 84, 4, fill=True)
    elif name == "scan":
        for pts in ([(14, 34), (14, 14), (34, 14)], [(62, 14), (82, 14), (82, 34)],
                    [(14, 62), (14, 82), (34, 82)], [(62, 82), (82, 82), (82, 62)]):
            line(pts)
        dot(48, 48, 10)
    elif name == "image":
        box(12, 16, 84, 80, 10)
        dot(34, 38, 6)
        line([(16, 68), (38, 48), (54, 62), (64, 53), (82, 68)])
    elif name == "upload":
        line([(48, 62), (48, 16)])
        line([(30, 34), (48, 16), (66, 34)])
        line([(16, 60), (16, 80), (80, 80), (80, 60)])
    elif name == "file":
        line([(26, 12), (56, 12), (74, 30), (74, 84), (26, 84), (26, 12)])
        line([(56, 12), (56, 30), (74, 30)])
    elif name == "download":
        line([(48, 12), (48, 56)])
        line([(30, 40), (48, 58), (66, 40)])
        line([(16, 68), (16, 84), (80, 84), (80, 68)])
    elif name == "check-circle":
        d.ellipse((10 * K, 10 * K, 86 * K, 86 * K), outline=color, width=sw)
        line([(30, 50), (43, 63), (68, 36)])
    elif name == "alert":
        d.ellipse((10 * K, 10 * K, 86 * K, 86 * K), outline=color, width=sw)
        line([(48, 28), (48, 54)])
        dot(48, 68, 5)
    elif name == "info":
        d.ellipse((10 * K, 10 * K, 86 * K, 86 * K), outline=color, width=sw)
        dot(48, 30, 5)
        line([(48, 44), (48, 68)])
    elif name == "folder":
        box(10, 30, 86, 80, 9)
        line([(12, 30), (12, 20), (34, 20), (43, 30)])
    elif name == "sun":
        d.ellipse((32 * K, 32 * K, 64 * K, 64 * K), outline=color, width=sw)
        import math
        for a in range(0, 360, 45):
            x, y = math.cos(math.radians(a)), math.sin(math.radians(a))
            line([(48 + 27 * x, 48 + 27 * y), (48 + 38 * x, 48 + 38 * y)])
    elif name == "moon":
        d.ellipse((16 * K, 12 * K, 84 * K, 80 * K), fill=color)
        d.ellipse((38 * K, 4 * K, 98 * K, 64 * K), fill=(0, 0, 0, 0))
    return im.resize((px, px), RESAMPLE.LANCZOS)


_ICONS = {}


def icon(name, color=None, size=20):
    """A CTkImage icon (cached)."""
    color = color or TEXT
    key = (name, color, size)
    if key not in _ICONS:
        _ICONS[key] = ctk.CTkImage(_draw_icon(name, color), size=(size, size))
    return _ICONS[key]


# ----------------------------------------------------------------- helpers
def friendly_error(exc):
    if isinstance(exc, stego.BongkobError):
        return str(exc)
    if isinstance(exc, FileNotFoundError):
        return "File not found."
    if isinstance(exc, PermissionError):
        return "Cannot read or write that file. Try another folder."
    if isinstance(exc, UnidentifiedImageError):
        return "This file is not a valid image."
    return f"Unexpected error: {exc}"


_SESSION_TMP = None


def temp_output(name):
    """A fresh temporary path for a result that is not saved yet. The folder
    is deleted when Bongkob closes."""
    global _SESSION_TMP
    if _SESSION_TMP is None:
        _SESSION_TMP = tempfile.mkdtemp(prefix="bongkob_")
        atexit.register(shutil.rmtree, _SESSION_TMP, ignore_errors=True)
    return os.path.join(tempfile.mkdtemp(dir=_SESSION_TMP), name)


def open_folder(path):
    """Show a file in the system file manager (selected if possible)."""
    path = os.path.abspath(path)
    try:
        if sys.platform.startswith("win"):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", path])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)])
    except Exception:
        pass


def short_path(path, limit=64):
    """Shorten a long path in the middle: C:\\Users\\...\\file.png"""
    path = os.path.normpath(path)
    if len(path) <= limit:
        return path
    keep = (limit - 3) // 2
    return path[:keep] + "..." + path[-keep:]


def is_file_mode(path):
    """Mode A files start with the BKEF marker."""
    with open(path, "rb") as f:
        return f.read(4) == imgcrypt.FILE_MAGIC


def fix_extension(path):
    """After Mode A decrypt, rename the file if its real format differs."""
    try:
        with Image.open(path) as im:
            fmt = im.format
    except Exception:
        return path
    ext = EXT_BY_FORMAT.get(fmt)
    root, current = os.path.splitext(path)
    if ext and current.lower() not in SAME_EXT.get(fmt, (ext,)):
        new = root + ext
        if not os.path.exists(new):
            os.replace(path, new)
            return new
    return path


# ----------------------------------------------------------------- widgets
def card(master, **kw):
    return ctk.CTkFrame(master, fg_color=CARD, border_width=1,
                        border_color=BORDER, corner_radius=16, **kw)


def card_title(master, icon_name, text):
    return ctk.CTkLabel(master, image=icon(icon_name, ACCENT_TEXT, 18),
                        text="  " + text, compound="left", anchor="w",
                        text_color=TEXT, font=ctk.CTkFont(size=14, weight="bold"))


def accent_button(master, text, command, icon_name=None, width=140, height=40):
    return ctk.CTkButton(
        master, text=("  " + text) if icon_name else text, command=command,
        image=icon(icon_name, "#ffffff", 18) if icon_name else None,
        compound="left", width=width, height=height, corner_radius=10,
        fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#ffffff",
        font=ctk.CTkFont(size=14, weight="bold"))


def ghost_button(master, text, command, width=140, height=36):
    return ctk.CTkButton(
        master, text=text, command=command, width=width, height=height,
        corner_radius=10, fg_color=INPUT, hover_color=ACTIVE_BG,
        border_width=1, border_color=BORDER, text_color=TEXT,
        font=ctk.CTkFont(size=13))


def segmented(master, values, command, width=0):
    return ctk.CTkSegmentedButton(
        master, values=values, command=command, height=36, corner_radius=10,
        fg_color=INPUT,
        selected_color=ACCENT if IS_DARK else "#cdb8f8",
        selected_hover_color=ACCENT_HOVER if IS_DARK else "#bda2f3",
        unselected_color=INPUT, unselected_hover_color=ACTIVE_BG,
        text_color=TEXT, font=ctk.CTkFont(size=13, weight="bold"),
        **({"width": width} if width else {}))


class DropZone(tk.Canvas):
    """A dashed box: click to choose a file, or drop a file on it.
    Shows an image preview (or a message) once something is loaded."""

    def __init__(self, master, kind="input", icon_name="image",
                 title="No image yet", hint="", height=190,
                 on_click=None, on_drop=None):
        super().__init__(master, bg=CARD, highlightthickness=0, bd=0)
        self.s = max(1.0, self.winfo_fpixels("1i") / 96.0)   # screen scaling
        self.configure(height=int(height * self.s), width=10)
        self.kind, self.icon_name = kind, icon_name
        self.title, self.hint = title, hint
        self.on_click, self.on_drop = on_click, on_drop
        self._pil, self._msg, self._caption = None, None, ""
        self._resample = RESAMPLE.LANCZOS
        self._keep, self._hover, self._drag = [], False, False
        self._family = ctk.CTkFont().cget("family")
        self.bind("<Configure>", lambda e: self._redraw())
        if on_click:
            self.configure(cursor="hand2")
            self.bind("<Button-1>", lambda e: self.on_click())
            self.bind("<Enter>", lambda e: self._set(hover=True))
            self.bind("<Leave>", lambda e: self._set(hover=False))
        self._setup_dnd()

    # -- drag and drop (needs tkinterdnd2, otherwise silently skipped)
    def _setup_dnd(self):
        if not (HAS_DND and self.on_drop):
            return
        try:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._dropped)
            self.dnd_bind("<<DropEnter>>", self._drag_in)
            self.dnd_bind("<<DropLeave>>", self._drag_out)
        except Exception:
            pass

    def _drag_in(self, event):
        self._set(drag=True)
        return event.action

    def _drag_out(self, event):
        self._set(drag=False)
        return event.action

    def _dropped(self, event):
        self._set(drag=False)
        try:
            paths = self.tk.splitlist(event.data)
        except Exception:
            paths = [event.data]
        if paths:
            self.on_drop(paths[0])
        return event.action

    def _set(self, hover=None, drag=None):
        if hover is not None:
            self._hover = hover
        if drag is not None:
            self._drag = drag
        self._redraw()

    # -- what to show
    def show_path(self, path, not_image_text="Not an image\n(encrypted file)"):
        self._caption = os.path.basename(path)
        try:
            with Image.open(path) as im:
                pic = im.convert("RGB")
            pic.thumbnail((1000, 1000))
            self._pil, self._msg = pic, None
            self._resample = RESAMPLE.LANCZOS
        except Exception:
            self._pil, self._msg = None, not_image_text
        self._redraw()

    def show_pil(self, pil, caption="", nearest=True):
        self._pil, self._msg, self._caption = pil.convert("RGB"), None, caption
        self._resample = RESAMPLE.NEAREST if nearest else RESAMPLE.LANCZOS
        self._redraw()

    def clear(self, text=None):
        self._pil, self._caption = None, ""
        self._msg = text
        self._redraw()

    # -- drawing
    def _font(self, px, bold=False):
        f = tkfont.Font(family=self._family, size=-max(1, int(px * self.s)),
                        weight="bold" if bold else "normal")
        self._keep.append(f)
        return f

    def _icon(self, name, color, px):
        pic = ImageTk.PhotoImage(_draw_icon(name, color, int(px * self.s)))
        self._keep.append(pic)
        return pic

    def _round_rect(self, x1, y1, x2, y2, r, **kw):
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        return self.create_polygon(pts, smooth=True, **kw)

    def _redraw(self):
        w, h = self.winfo_width(), self.winfo_height()
        if w < 30 or h < 30:
            return
        self.delete("all")
        self._keep = []
        s = self.s
        empty = self._pil is None and self._msg is None
        dashed = empty and self.kind == "input"
        active = self._drag or (self._hover and self.on_click)
        kw = {"outline": ACCENT if active else (BORDER_DASH if dashed else BORDER),
              "fill": ACTIVE_BG if self._drag else ZONE,
              "width": max(1, int(1.5 * s))}
        if dashed:
            kw["dash"] = (int(6 * s), int(5 * s))
        pad = int(2 * s)
        self._round_rect(pad, pad, w - pad, h - pad, int(16 * s), **kw)
        cx, cap_h = w / 2, (int(18 * s) if self._caption else 0)

        if self._pil is not None:
            aw, ah = w - int(20 * s), h - int(18 * s) - cap_h
            scale = min(aw / self._pil.width, ah / self._pil.height, 3.0)
            size = (max(1, int(self._pil.width * scale)),
                    max(1, int(self._pil.height * scale)))
            pic = ImageTk.PhotoImage(self._pil.resize(size, self._resample))
            self._keep.append(pic)
            self.create_image(cx, (h - cap_h) / 2, image=pic)
        elif self._msg is not None:
            cy = h / 2 - cap_h / 2
            self.create_image(cx, cy - 30 * s,
                              image=self._icon("file", ACCENT_TEXT, 36))
            self.create_text(cx, cy + 14 * s, text=self._msg, fill=TEXT,
                             justify="center", font=self._font(13))
        else:
            cy = h / 2
            self.create_image(cx, cy - 36 * s,
                              image=self._icon(self.icon_name, "#6d5aa0", 46))
            self.create_text(cx, cy + 6 * s, text=self.title, fill=TEXT,
                             justify="center", font=self._font(15, bold=True))
            if self.hint:
                self.create_text(cx, cy + 30 * s, text=self.hint, fill=MUTED,
                                 justify="center", font=self._font(12))
        if self._caption:
            self.create_text(cx, h - 18 * s, text=self._caption, fill=MUTED,
                             font=self._font(11))


class ImagePanel(ctk.CTkFrame):
    """A card with a title and a DropZone inside."""

    def __init__(self, master, title, icon_name="image", kind="input",
                 placeholder="No image yet", hint="", height=190,
                 on_pick=None, on_drop=None, zone_icon=None,
                 footer=None, spacer=False):
        super().__init__(master, fg_color=CARD, border_width=1,
                         border_color=BORDER, corner_radius=16)
        card_title(self, icon_name, title).pack(fill="x", padx=18, pady=(14, 8))
        # the footer is packed first (at the bottom) so it never gets squeezed
        self.footer_button = None
        if footer:                     # a button under the zone
            text, command, ic = footer
            self.footer_button = accent_button(self, text, command, ic,
                                               width=200, height=40)
            self.footer_button.pack(side="bottom", fill="x", padx=16,
                                    pady=(0, 16))
        elif spacer:                   # keeps two side-by-side cards equal
            ctk.CTkFrame(self, fg_color="transparent", height=40).pack(
                side="bottom", fill="x", padx=16, pady=(0, 16))
        self.zone = DropZone(
            self, kind=kind, title=placeholder, hint=hint, height=height,
            icon_name=zone_icon or ("image" if kind == "input" else "lock"),
            on_click=on_pick, on_drop=on_drop)
        self.zone.pack(fill="both", expand=True, padx=16,
                       pady=(0, 10 if (footer or spacer) else 16))

    def show(self, path, not_image_text="Not an image\n(encrypted file)"):
        self.zone.show_path(path, not_image_text)

    def show_image(self, pil_image, caption=""):
        self.zone.show_pil(pil_image, caption)

    def clear(self, text=None, keep_caption=False):
        self.zone.clear(text)


class PasswordField(ctk.CTkFrame):
    def __init__(self, master, placeholder="Password", toggle=True):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        box = ctk.CTkFrame(self, fg_color=INPUT, border_width=1,
                           border_color=BORDER, corner_radius=10, height=42)
        box.grid(row=0, column=0, columnspan=1 if toggle else 2, sticky="ew")
        box.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(box, image=icon("lock", MUTED, 16), text="").grid(
            row=0, column=0, padx=(12, 4), pady=9)
        self.entry = ctk.CTkEntry(
            box, placeholder_text=placeholder, show="•", height=34,
            fg_color="transparent", border_width=0, text_color=TEXT,
            placeholder_text_color=MUTED)
        self.entry.grid(row=0, column=1, sticky="ew", padx=(0, 8))
        if toggle:
            self.check = ctk.CTkCheckBox(
                self, text="Show", width=70, checkbox_width=18,
                checkbox_height=18, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                border_color=BORDER, text_color=MUTED, command=self._toggle)
            self.check.grid(row=0, column=1, padx=(12, 0))

    def _toggle(self):
        self.entry.configure(show="" if self.check.get() else "•")

    def get(self):
        return self.entry.get()


class SettingsPassword(ctk.CTkFrame):
    """A labelled password box. Lock icon, dots, and Show inside the box.
    The confirm box can show a small "Passwords match" badge."""

    def __init__(self, master, label, placeholder, toggle=True):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(self, text=label, anchor="w", text_color=TEXT,
                     font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 4))
        box = ctk.CTkFrame(self, fg_color=INPUT, border_width=1,
                           border_color=BORDER, corner_radius=10, height=38)
        box.grid(row=1, column=0, sticky="ew")
        box.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(box, image=icon("lock", MUTED, 15), text="").grid(
            row=0, column=0, padx=(12, 2), pady=4)
        self.entry = ctk.CTkEntry(
            box, placeholder_text=placeholder, show="•", height=30,
            fg_color="transparent", border_width=0, text_color=TEXT,
            placeholder_text_color=MUTED)
        self.entry.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        side = ctk.CTkFrame(box, fg_color="transparent", width=1, height=1)
        side.grid(row=0, column=2, padx=(0, 8))
        self._shown = False
        self.eye = None
        if toggle:
            self.eye = ctk.CTkButton(
                side, text=" Show", image=icon("eye", MUTED, 14),
                compound="left", width=62, height=26, corner_radius=8,
                fg_color="transparent", hover_color=ACTIVE_BG,
                text_color=MUTED, font=ctk.CTkFont(size=12),
                command=self._toggle)
            self.eye.pack(side="left")
        self.badge = ctk.CTkLabel(
            side, text="", compound="left", height=24, corner_radius=8,
            font=ctk.CTkFont(size=11))

    def _toggle(self):
        self._shown = not self._shown
        self.entry.configure(show="" if self._shown else "•")
        self.eye.configure(text=" Hide" if self._shown else " Show",
                           image=icon("eye-off" if self._shown else "eye",
                                      MUTED, 14))

    def set_badge(self, kind):
        """kind: "ok", "bad" or None (hidden)."""
        if kind == "ok":
            self.badge.configure(text="  Passwords match", fg_color=OK_TINT,
                                 text_color=OK, image=icon("check-circle", OK, 13))
        elif kind == "bad":
            self.badge.configure(text="  Do not match", fg_color=ERR_TINT,
                                 text_color=ERR, image=icon("alert", ERR, 13))
        if kind:
            self.badge.pack(side="left")
        else:
            self.badge.pack_forget()

    def get(self):
        return self.entry.get()


def textbox(master, **kw):
    return ctk.CTkTextbox(master, fg_color=INPUT, border_width=1,
                          border_color=BORDER, corner_radius=10,
                          text_color=TEXT, **kw)


# ----------------------------------------------------------------- pages
class Page(ctk.CTkFrame):
    """Base page: title, how-to tip, body area, progress bar, result banner."""

    tips_visible = True              # set by the App before pages are built

    def __init__(self, master, title, subtitle, howto=None):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(head, text=title, anchor="w", text_color=TEXT,
                     font=ctk.CTkFont(size=26, weight="bold")).pack(fill="x")
        ctk.CTkLabel(head, text=subtitle, anchor="w", text_color=MUTED,
                     font=ctk.CTkFont(size=13)).pack(fill="x")

        # short "How to use" tip (can be turned off in the sidebar)
        self.tip = None
        if howto:
            self.tip = ctk.CTkFrame(head, fg_color=INPUT, corner_radius=10,
                                    border_width=1, border_color=BORDER)
            ctk.CTkLabel(self.tip, image=icon("info", ACCENT_TEXT, 16),
                         text="").pack(side="left", padx=(12, 8), pady=5)
            ctk.CTkLabel(self.tip, text=howto, anchor="w", justify="left",
                         wraplength=700, text_color=MUTED,
                         font=ctk.CTkFont(size=12)).pack(
                side="left", fill="x", expand=True, padx=(0, 12), pady=3)
            self.set_tip_visible(Page.tips_visible)

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=2, column=0, sticky="ew", pady=(6, 0))
        foot.grid_columnconfigure(0, weight=1)
        self.progress = ctk.CTkProgressBar(foot, mode="indeterminate", height=6,
                                           fg_color=INPUT, progress_color=ACCENT)
        self.status = ctk.CTkLabel(foot, text="", anchor="w", wraplength=780,
                                   justify="left", font=ctk.CTkFont(size=13))
        self.status.grid(row=1, column=0, sticky="ew")

        # big result banner: icon + headline + details (+ Open folder)
        self.banner = ctk.CTkFrame(foot, corner_radius=14, border_width=1)
        self.banner.grid_columnconfigure(1, weight=1)
        self.b_icon = ctk.CTkLabel(self.banner, text="")
        self.b_icon.grid(row=0, column=0, rowspan=2, padx=(16, 12), pady=8)
        self.b_title = ctk.CTkLabel(self.banner, text="", anchor="w",
                                    justify="left", wraplength=470,
                                    text_color=TEXT,
                                    font=ctk.CTkFont(size=15, weight="bold"))
        self.b_title.grid(row=0, column=1, sticky="sw", pady=(6, 0))
        self.b_detail = ctk.CTkLabel(self.banner, text="", anchor="w",
                                     justify="left", wraplength=470,
                                     text_color=MUTED, font=ctk.CTkFont(size=12))
        self.b_detail.grid(row=1, column=1, sticky="nw", pady=(0, 6))
        # width/height 1: an empty CTkFrame would otherwise be 200 px tall
        actions = ctk.CTkFrame(self.banner, fg_color="transparent",
                               width=1, height=1)
        actions.grid(row=0, column=2, rowspan=2, padx=(8, 16))
        self.b_actions = actions
        self.banner.bind("<Configure>", self._fit_banner, add="+")
        self.b_save = ctk.CTkButton(
            actions, text="  Save as...", image=icon("download", "#ffffff", 16),
            compound="left", width=130, height=34, corner_radius=10,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color="#ffffff",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._save_result)
        self.b_send = ctk.CTkButton(
            actions, text="  Send with SecureChat",
            image=icon("upload", "#ffffff", 16), compound="left", width=196,
            height=34, corner_radius=10, fg_color=ACCENT,
            hover_color=ACCENT_HOVER, text_color="#ffffff",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._send_to_securechat)
        self.b_open = ctk.CTkButton(
            actions, text="  Open folder", image=icon("folder", TEXT, 16),
            compound="left", width=130, height=34, corner_radius=10,
            fg_color=INPUT, hover_color=ACTIVE_BG, border_width=1,
            border_color=BORDER, text_color=TEXT, font=ctk.CTkFont(size=13),
            command=self._open_saved_folder)
        self._saved_path = None
        self._temp_path = None           # a result that is not saved yet
        self._unsaved = False
        self._save_cfg = {}
        self._detail = None
        self._shareable = False
        self.buttons = []

    def set_tip_visible(self, visible):
        if self.tip is None:
            return
        if visible:
            self.tip.pack(fill="x", pady=(8, 0))
        else:
            self.tip.pack_forget()

    def _fit_banner(self, event=None):
        """Wrap the banner text so it never runs under the buttons."""
        acts = (self.b_actions.winfo_reqwidth()
                if self.b_actions.winfo_ismapped() else 0)
        avail = (self.banner.winfo_width() - self.b_icon.winfo_reqwidth()
                 - acts - 90)
        avail = max(220, avail)
        if abs(avail - getattr(self, "_wrap", 0)) > 6:
            self._wrap = avail
            self.b_title.configure(wraplength=avail)
            self.b_detail.configure(wraplength=avail)

    def _open_saved_folder(self):
        if self._saved_path:
            open_folder(self._saved_path)

    def _send_to_securechat(self):
        unsaved = self._unsaved
        path = self._temp_path if unsaved else self._saved_path
        if not path:
            return
        shown = None if unsaved else path

        def work():
            # a result that is not saved yet is copied to a stable folder
            return share.send_to_securechat(
                share.stage_for_send(path) if unsaved else path)

        def done(msg):
            self.set_status("Sent to SecureChat", OK, path=shown, detail=msg,
                            shareable=True, unsaved=unsaved)

        def fail(exc):
            self.set_status(friendly_error(exc), ERR, path=shown,
                            shareable=True, unsaved=unsaved)

        self.run(work, done, fail)

    def offer_save(self, temp_path, title, detail, save_cfg, shareable=True):
        """Show a finished result first. The user decides to save it."""
        self._temp_path, self._save_cfg = temp_path, save_cfg
        self._detail, self._shareable = detail, shareable
        self.set_status(title, OK, detail="Not saved yet. Click Save as... "
                        "to keep a copy.\n" + detail,
                        shareable=shareable, unsaved=True)

    def _save_result(self):
        if not (self._unsaved and self._temp_path
                and os.path.isfile(self._temp_path)):
            return
        dest = filedialog.asksaveasfilename(**self._save_cfg)
        if dest:
            self.save_to(dest)

    def save_to(self, dest):
        try:
            shutil.copy2(self._temp_path, dest)
        except OSError as exc:
            return self.set_status(friendly_error(exc), ERR, unsaved=True,
                                   shareable=self._shareable)
        self.set_status("Saved", OK, path=dest, detail=self._detail,
                        shareable=self._shareable)

    def set_status(self, text, color=None, path=None, detail=None,
                   shareable=False, unsaved=False):
        """Plain text for info. A big icon banner for success (OK) and
        errors (ERR). `path` adds the saved file and an Open folder button.
        `shareable` also adds Send with SecureChat (encrypted outputs only)."""
        color = color or INFO
        if not unsaved:
            self._unsaved = False
        if not text or color not in (OK, ERR):
            self.banner.grid_remove()
            self.status.grid()
            self.status.configure(text=text, text_color=color)
            return
        good = color == OK
        self.status.grid_remove()
        self.banner.configure(fg_color=OK_TINT if good else ERR_TINT,
                              border_color=color)
        self.b_icon.configure(
            image=icon("check-circle" if good else "alert", color, 34))
        self.b_title.configure(text=text)
        lines = ([short_path(path)] if path else []) + ([detail] if detail else [])
        self.b_detail.configure(text="\n".join(lines))
        if lines:
            self.b_detail.grid()
        else:
            self.b_detail.grid_remove()
        self._unsaved = unsaved
        if not unsaved:
            self._saved_path = path
        self.b_save.pack_forget()
        self.b_send.pack_forget()
        self.b_open.pack_forget()
        if unsaved:                      # Save as... is the main action
            self.b_save.pack(side="left", padx=(0, 8))
        can_send = shareable and (
            share.is_sendable(self._temp_path if unsaved else path or ""))
        if can_send:
            ghost = unsaved              # secondary look next to Save as...
            self.b_send.configure(
                fg_color=INPUT if ghost else ACCENT,
                hover_color=ACTIVE_BG if ghost else ACCENT_HOVER,
                text_color=ACCENT_TEXT if ghost else "#ffffff",
                border_width=1 if ghost else 0, border_color=BORDER,
                image=icon("upload", ACCENT_TEXT if ghost else "#ffffff", 16))
            self.b_send.pack(side="left", padx=(0, 8))
        if path and not unsaved:
            self.b_open.pack(side="left")
        if unsaved or can_send or (path and not unsaved):
            self.b_actions.grid()
        else:
            self.b_actions.grid_remove()       # no buttons: keep it slim
        self.banner.grid(row=1, column=0, sticky="ew")

    def busy(self, on):
        if on:
            self.progress.grid(row=0, column=0, sticky="ew", pady=(0, 6))
            self.progress.start()
            self.set_status("Working...", INFO)
        else:
            self.progress.stop()
            self.progress.grid_remove()
        for b in self.buttons:
            b.configure(state="disabled" if on else "normal")

    def run(self, work, done, fail=None):
        """Run `work` in a thread so the window does not freeze."""
        self.busy(True)
        q = queue.Queue()

        def target():
            try:
                q.put((True, work()))
            except Exception as exc:       # shown to the user, not hidden
                q.put((False, exc))

        threading.Thread(target=target, daemon=True).start()
        self._poll(q, done, fail)

    def _poll(self, q, done, fail=None):
        if not self.winfo_exists():          # window was rebuilt (theme switch)
            return
        try:
            ok, result = q.get_nowait()
        except queue.Empty:
            self.after(60, lambda: self._poll(q, done, fail))
            return
        self.busy(False)
        if ok:
            done(result)
        elif fail:
            fail(result)
        else:
            self.set_status(friendly_error(result), ERR)


class EncryptPage(Page):
    def __init__(self, master):
        super().__init__(master, "Encrypt / Decrypt Image",
                         "Protect a whole image with a password.",
                         howto="1. Drop or choose an image.   2. Pick a mode and type a password.   3. Click Encrypt. To open it again, switch to Decrypt.")
        self.path = None
        b = self.body
        b.grid_columnconfigure((0, 1), weight=1, uniform="cols")

        self.action = segmented(b, ["Encrypt", "Decrypt"], self._switch, width=240)
        self.action.set("Encrypt")
        self.action.grid(row=0, column=0, columnspan=2, pady=(0, 14))

        self.input_box = ImagePanel(
            b, "Input image", "upload", hint="Drag & drop or click to upload",
            height=205, on_pick=self._choose, on_drop=self.set_input,
            footer=("Choose file...", self._choose, "file"))
        self.input_box.grid(row=1, column=0, padx=(0, 8), sticky="nsew")
        self.result_box = ImagePanel(b, "Result", "lock", kind="output",
                                     height=205, spacer=True)
        self.result_box.grid(row=1, column=1, padx=(8, 0), sticky="nsew")

        ctl = card(b)
        ctl.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(14, 0))

        self.choose = self.input_box.footer_button

        # header: title on the left, mode switch on the right
        head = ctk.CTkFrame(ctl, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(14, 8))
        self.settings_icon = ctk.CTkLabel(head, text="",
                                          image=icon("lock", ACCENT_TEXT, 18))
        self.settings_icon.pack(side="left")
        self.settings_title = ctk.CTkLabel(
            head, text="Encryption Settings", text_color=TEXT,
            font=ctk.CTkFont(size=15, weight="bold"))
        self.settings_title.pack(side="left", padx=(8, 6))
        ctk.CTkLabel(head, text="", image=icon("info", MUTED, 14)).pack(
            side="left")
        self.mode = segmented(head,
                              ["Mode A: Secure File", "Mode B: Noise Image"],
                              self._mode_hint, width=330)
        self.mode.set("Mode A: Secure File")
        self.mode.pack(side="right")

        # one-line explanation of the selected mode
        strip = ctk.CTkFrame(ctl, fg_color=INPUT, border_width=1,
                             border_color=BORDER, corner_radius=10)
        strip.pack(fill="x", padx=20, pady=(0, 12))
        ctk.CTkLabel(strip, text="", image=icon("info", MUTED, 15)).pack(
            side="left", padx=(12, 8), pady=8)
        self.badge = ctk.CTkLabel(
            strip, text="Mode A", width=62, height=22, corner_radius=6,
            fg_color=ACTIVE_BG, text_color=ACCENT_TEXT,
            font=ctk.CTkFont(size=11, weight="bold"))
        self.badge.pack(side="left")
        self.hint = ctk.CTkLabel(strip, text="", text_color=MUTED, anchor="w",
                                 justify="left", wraplength=760,
                                 font=ctk.CTkFont(size=12))
        self.hint.pack(side="left", fill="x", expand=True, padx=(10, 12))

        # two password boxes side by side
        cols = ctk.CTkFrame(ctl, fg_color="transparent")
        cols.pack(fill="x", padx=20)
        cols.grid_columnconfigure((0, 1), weight=1, uniform="pw")
        self.pw = SettingsPassword(cols, "Password", "Enter password")
        self.pw.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self.confirm = SettingsPassword(cols, "Confirm Password",
                                        "Repeat password", toggle=False)
        self.confirm.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        for field in (self.pw, self.confirm):
            field.entry.bind("<KeyRelease>", self._check_match, add="+")

        foot = ctk.CTkFrame(ctl, fg_color="transparent")
        foot.pack(fill="x", padx=20, pady=(12, 16))
        self.go = accent_button(foot, "Encrypt Image", self._go, "lock",
                                width=190, height=42)
        self.go.pack(side="right")
        self.buttons = [self.choose, self.go]
        self._mode_hint()

    # -- ui state
    def _switch(self, _=None):
        encrypting = self.action.get() == "Encrypt"
        self.go.configure(text="  Encrypt Image" if encrypting
                          else "  Decrypt Image")
        self.settings_title.configure(
            text="Encryption Settings" if encrypting else "Decryption Settings")
        if encrypting:
            self.mode.pack(side="right")
            self.confirm.grid()
            self.pw.grid(columnspan=1, padx=(0, 8))
        else:
            self.mode.pack_forget()
            self.confirm.grid_remove()
            self.pw.grid(columnspan=2, padx=0)
        self.path = None
        self.input_box.clear()
        self.result_box.clear()
        self.confirm.set_badge(None)
        self._mode_hint()
        self.set_status("")

    def _mode_hint(self, _=None):
        if self.action.get() == "Decrypt":
            self.badge.configure(text="Auto")
            self.hint.configure(
                text="The mode is detected from the file. Enter the password "
                     "you used to encrypt it.")
        elif self.mode.get().startswith("Mode A"):
            self.badge.configure(text="Mode A")
            self.hint.configure(
                text="Most secure. Output is a .bkob file, not an image. "
                     "Decrypting gives back the exact same file.")
        else:
            self.badge.configure(text="Mode B")
            self.hint.configure(
                text="Output is a PNG that looks like noise, so you can view "
                     "it. Keep it a PNG: resaving or screenshots break it.")

    def _check_match(self, _=None):
        if self.action.get() != "Encrypt" or not self.confirm.get():
            return self.confirm.set_badge(None)
        self.confirm.set_badge("ok" if self.pw.get() == self.confirm.get()
                               else "bad")

    # -- actions
    def _choose(self):
        types = IMAGE_TYPES if self.action.get() == "Encrypt" else [
            ("Encrypted files", "*.bkob *.png"), ("All files", "*.*")]
        path = filedialog.askopenfilename(filetypes=types)
        if path:
            self.set_input(path)

    def set_input(self, path):
        self.path = path
        self.input_box.show(path)
        self.result_box.clear()
        self.set_status("")

    def _go(self):
        if not self.path:
            return self.set_status("Choose a file first.", ERR)
        pw = self.pw.get()
        if not pw:
            return self.set_status("Enter a password.", ERR)
        if self.action.get() == "Encrypt":
            if pw != self.confirm.get():
                return self.set_status("Passwords do not match.", ERR)
            mode = "file" if self.mode.get().startswith("Mode A") else "pixel"
            self.start_encrypt(mode, pw)
        else:
            self.start_decrypt(pw)

    def start_encrypt(self, mode, pw, out=None):
        """Encrypt now and show the result. The user saves it afterwards."""
        src = self.path
        base = os.path.splitext(os.path.basename(src))[0]
        name = base + (".bkob" if mode == "file" else "_scrambled.png")
        out = out or temp_output(name)

        def work():
            if mode == "file":
                imgcrypt.encrypt_file(src, out, pw)
            else:
                imgcrypt.scramble_image(src, out, pw)
            return out

        def done(p):
            self.result_box.show(p, "Encrypted file\n(not an image)")
            file_mode = mode == "file"
            self.offer_save(
                p, "Image encrypted",
                "Keep your password safe. Without it nobody can open the file."
                if file_mode else
                "Keep it a PNG: resaving or screenshots break it.",
                dict(initialfile=name,
                     defaultextension=".bkob" if file_mode else ".png",
                     filetypes=[("Bongkob encrypted file", "*.bkob")]
                     if file_mode else [("PNG image", "*.png")]))

        self.run(work, done)

    def start_decrypt(self, pw, out=None):
        """Decrypt now and show the result. The user saves it afterwards."""
        src = self.path
        base = os.path.splitext(os.path.basename(src))[0]
        out = out or temp_output(base + "_restored.png")

        def work():
            if is_file_mode(src):
                imgcrypt.decrypt_file(src, out, pw)
                return fix_extension(out)
            imgcrypt.unscramble_image(src, out, pw)
            return out

        def done(p):
            self.result_box.show(p)
            ext = os.path.splitext(p)[1] or ".png"
            self.offer_save(
                p, "Image decrypted", "This is the original image again.",
                dict(initialfile=base + "_restored" + ext,
                     defaultextension=ext,
                     filetypes=[("Image", "*" + ext), ("All files", "*.*")]),
                shareable=False)

        self.run(work, done)


class HidePage(Page):
    def __init__(self, master):
        super().__init__(master, "Hide Message",
                         "Encrypt a secret message and hide it inside an image.",
                         howto="1. Drop or choose a cover image.   2. Type your message and a password.   3. Click Hide message. Keep the result as a PNG.")
        self.path = None
        self.max_bytes = None
        b = self.body
        b.grid_columnconfigure((0, 1), weight=1, uniform="cols")

        self.cover_box = ImagePanel(
            b, "Cover image", "image", hint="PNG, BMP or JPEG. Drag & drop or click",
            height=195, on_pick=self._choose, on_drop=self.set_cover)
        self.cover_box.grid(row=0, column=0, padx=(0, 8), sticky="nsew")
        self.result_box = ImagePanel(b, "Stego image", "eye-off", kind="output",
                                     height=195)
        self.result_box.grid(row=0, column=1, padx=(8, 0), sticky="nsew")

        ctl = card(b)
        ctl.grid(row=1, column=0, columnspan=2, pady=(14, 0))
        inner = ctk.CTkFrame(ctl, fg_color="transparent")
        inner.pack(padx=24, pady=18)
        inner.grid_columnconfigure((0, 1), weight=1, uniform="pw")

        top = ctk.CTkFrame(inner, fg_color="transparent")
        top.grid(row=0, column=0, columnspan=2, sticky="ew")
        self.choose = accent_button(top, "Choose cover...", self._choose,
                                    "image", width=170, height=38)
        self.choose.pack(side="left")
        self.capacity = ctk.CTkLabel(top, text="Capacity: -", text_color=MUTED,
                                     font=ctk.CTkFont(size=12))
        self.capacity.pack(side="left", padx=14)

        self.msg = textbox(inner, width=640, height=92)
        self.msg.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.msg.bind("<KeyRelease>", self._counter)
        self.counter = ctk.CTkLabel(inner, text="0 bytes", text_color=MUTED,
                                    anchor="e", font=ctk.CTkFont(size=11))
        self.counter.grid(row=2, column=0, columnspan=2, sticky="e")

        self.pw = PasswordField(inner, toggle=False)
        self.pw.grid(row=3, column=0, sticky="ew", padx=(0, 6), pady=(4, 0))
        self.confirm = PasswordField(inner, "Repeat password", toggle=False)
        self.confirm.grid(row=3, column=1, sticky="ew", padx=(6, 0), pady=(4, 0))
        self.show_pw = ctk.CTkCheckBox(
            inner, text="Show passwords", checkbox_width=18, checkbox_height=18,
            fg_color=ACCENT, hover_color=ACCENT_HOVER, border_color=BORDER,
            text_color=MUTED, command=self._toggle_pw)
        self.show_pw.grid(row=4, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.go = accent_button(inner, "Hide message", self._go, width=300,
                                height=44)
        self.go.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        self.buttons = [self.choose, self.go]

    def _toggle_pw(self):
        show = "" if self.show_pw.get() else "•"
        self.pw.entry.configure(show=show)
        self.confirm.entry.configure(show=show)

    def _choose(self):
        path = filedialog.askopenfilename(
            filetypes=[("Images", "*.png *.bmp *.jpg *.jpeg *.webp"),
                       ("All files", "*.*")])
        if path:
            self.set_cover(path)

    def set_cover(self, path):
        try:
            cap = stego.capacity_bytes(path)
        except Exception as exc:
            return self.set_status(friendly_error(exc), ERR)
        self.path = path
        self.max_bytes = max(0, cap - crypto.MIN_BLOB)
        self.cover_box.show(path)
        self.result_box.clear()
        self.capacity.configure(text=f"Max message: {self.max_bytes} bytes")
        try:
            with Image.open(path) as im:
                fmt = im.format
        except Exception:
            fmt = None
        if fmt not in ("PNG", "BMP"):
            self.set_status(
                f"{fmt} cover: it will be converted. The stego image is saved "
                "as PNG (the file can be bigger).", INFO)
        else:
            self.set_status("")
        self._counter()

    def _counter(self, _=None):
        n = len(self.msg.get("1.0", "end-1c").encode("utf-8"))
        if self.max_bytes is None:
            self.counter.configure(text=f"{n} bytes", text_color=MUTED)
        else:
            over = n > self.max_bytes
            self.counter.configure(text=f"{n} / {self.max_bytes} bytes",
                                   text_color=ERR if over else MUTED)

    def _go(self):
        if not self.path:
            return self.set_status("Choose a cover image first.", ERR)
        text = self.msg.get("1.0", "end-1c")
        if not text.strip():
            return self.set_status("Type a message to hide.", ERR)
        if len(text.encode("utf-8")) > self.max_bytes:
            return self.set_status("Message is too big for this image. "
                                   "Use a larger image or a shorter message.", ERR)
        pw = self.pw.get()
        if not pw:
            return self.set_status("Enter a password.", ERR)
        if pw != self.confirm.get():
            return self.set_status("Passwords do not match.", ERR)
        self.start_hide(text, pw)

    def start_hide(self, text, pw, out=None):
        """Hide now and show the result. The user saves it afterwards."""
        src = self.path
        name = os.path.splitext(os.path.basename(src))[0] + "_stego.png"
        out = out or temp_output(name)

        def work():
            secure.hide_secret(src, text, pw, out)
            return out

        def done(p):
            self.result_box.show(p)
            self.offer_save(
                p, "Message hidden in the image",
                "Keep it as a PNG. Resizing, screenshots or JPEG conversion "
                "destroy the message.",
                dict(initialfile=name, defaultextension=".png",
                     filetypes=[("PNG image", "*.png")]))

        self.run(work, done)


class RevealPage(Page):
    def __init__(self, master):
        super().__init__(master, "Reveal Message",
                         "Read a hidden message from a Bongkob image.",
                         howto="1. Drop the stego PNG.   2. Enter the password.   3. Click Reveal message.")
        self.path = None
        b = self.body
        b.grid_columnconfigure((0, 1), weight=1, uniform="cols")

        self.box = ImagePanel(
            b, "Stego image", "image", height=280,
            hint="Drag & drop or click to upload",
            on_pick=self._choose, on_drop=self.set_input)
        self.box.grid(row=0, column=0, padx=(0, 8), sticky="nsew")

        right = card(b)
        right.grid(row=0, column=1, padx=(8, 0), sticky="nsew")
        card_title(right, "eye", "Message").pack(fill="x", padx=18, pady=(14, 8))
        inner = ctk.CTkFrame(right, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=18, pady=(0, 16))
        inner.grid_columnconfigure(0, weight=1)
        inner.grid_rowconfigure(3, weight=1)

        self.choose = ghost_button(inner, "Choose image...", self._choose,
                                   width=170)
        self.choose.grid(row=0, column=0, sticky="w")
        self.pw = PasswordField(inner)
        self.pw.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        self.go = accent_button(inner, "Reveal message", self._go, "eye",
                                width=200, height=42)
        self.go.grid(row=2, column=0, sticky="ew", pady=(12, 10))
        self.out = textbox(inner, width=300, height=140)
        self.out.grid(row=3, column=0, sticky="nsew")
        self.out.configure(state="disabled")
        self.copy = ghost_button(inner, "Copy message", self._copy, width=150)
        self.copy.grid(row=4, column=0, sticky="e", pady=(10, 0))
        self.buttons = [self.choose, self.go]

    def _choose(self):
        path = filedialog.askopenfilename(
            filetypes=[("PNG / BMP", "*.png *.bmp"), ("All files", "*.*")])
        if path:
            self.set_input(path)

    def set_input(self, path):
        self.path = path
        self.box.show(path)
        self._show_text("")
        self.set_status("")

    def _show_text(self, text):
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.insert("1.0", text)
        self.out.configure(state="disabled")

    def _go(self):
        if not self.path:
            return self.set_status("Choose an image first.", ERR)
        if not self.pw.get():
            return self.set_status("Enter the password.", ERR)
        self.start_reveal(self.pw.get())

    def start_reveal(self, pw):
        src = self.path
        self._show_text("")

        def work():
            return secure.reveal_secret(src, pw)

        def done(text):
            self._show_text(text)
            self.set_status("Message revealed", OK)

        self.run(work, done)

    def _copy(self):
        text = self.out.get("1.0", "end-1c")
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.set_status("Copied to clipboard", OK)


def _result_rows(panel, rows, start=1):
    """Label / value rows inside a results card. Returns {key: value label}."""
    values = {}
    for i, (key, title) in enumerate(rows, start=start):
        ctk.CTkLabel(panel, text=title, anchor="w", text_color=MUTED,
                     font=ctk.CTkFont(size=13)).grid(
            row=i, column=0, sticky="w", padx=(18, 14), pady=3)
        lab = ctk.CTkLabel(panel, text="-", anchor="w", text_color=TEXT,
                           font=ctk.CTkFont(size=13, weight="bold"))
        lab.grid(row=i, column=1, sticky="w", padx=(0, 18), pady=3)
        values[key] = lab
    return values


class AnalysisPage(Page):
    ROWS = [("psnr", "PSNR"), ("ssim", "SSIM"), ("mse", "MSE"),
            ("changed", "Values changed"), ("maxdiff", "Biggest change"),
            ("ent_a", "Entropy (original)"), ("ent_b", "Entropy (compared)")]

    def __init__(self, master):
        super().__init__(master, "Analysis",
                         "Compare two images: quality, histograms and randomness.",
                         howto="1. Choose the original and a second image of the same size.   2. Click Compare to see PSNR, SSIM and histograms.")
        self.a = self.b = None
        self._chart = None
        bd = self.body
        bd.grid_columnconfigure((0, 1), weight=1, uniform="img")
        bd.grid_columnconfigure(2, weight=2, minsize=340)

        self.box_a = ImagePanel(bd, "Original", "image", height=150,
                                hint="Drop or click",
                                on_pick=lambda: self._choose("a"),
                                on_drop=lambda p: self.set_image("a", p))
        self.box_a.grid(row=0, column=0, padx=(0, 8), sticky="nsew")
        self.box_b = ImagePanel(bd, "Compared image", "image", height=150,
                                hint="Drop or click",
                                on_pick=lambda: self._choose("b"),
                                on_drop=lambda p: self.set_image("b", p))
        self.box_b.grid(row=0, column=1, padx=8, sticky="nsew")

        panel = card(bd)
        panel.grid(row=0, column=2, padx=(8, 0), sticky="nsew")
        panel.grid_columnconfigure(1, weight=1)
        card_title(panel, "chart", "Results").grid(
            row=0, column=0, columnspan=2, sticky="w", padx=18, pady=(14, 6))
        self.values = _result_rows(panel, self.ROWS)
        self.verdict = ctk.CTkLabel(panel, text="", anchor="w", justify="left",
                                    wraplength=300, text_color=ACCENT_TEXT,
                                    font=ctk.CTkFont(size=12))
        self.verdict.grid(row=len(self.ROWS) + 1, column=0, columnspan=2,
                          sticky="w", padx=18, pady=(6, 14))

        btns = ctk.CTkFrame(bd, fg_color="transparent")
        btns.grid(row=1, column=0, columnspan=3, pady=(12, 8), sticky="w")
        self.choose_a = ghost_button(btns, "Choose original...",
                                     lambda: self._choose("a"), width=160)
        self.choose_a.pack(side="left", padx=(0, 8))
        self.choose_b = ghost_button(btns, "Choose compared...",
                                     lambda: self._choose("b"), width=160)
        self.choose_b.pack(side="left", padx=8)
        self.go = accent_button(btns, "Compare", self._go, "chart",
                                width=140, height=36)
        self.go.pack(side="left", padx=8)
        self.buttons = [self.choose_a, self.choose_b, self.go]

        self.chart_card = card(bd)
        self.chart_card.grid(row=2, column=0, columnspan=3, sticky="ew")
        self.chart_card.grid_remove()               # shown after Compare
        card_title(self.chart_card, "chart", "Histograms").pack(
            fill="x", padx=18, pady=(12, 0))
        self.chart_label = ctk.CTkLabel(self.chart_card, text="")
        self.chart_label.pack(padx=12, pady=(4, 12))

    def _choose(self, which):
        path = filedialog.askopenfilename(filetypes=IMAGE_TYPES)
        if path:
            self.set_image(which, path)

    def set_image(self, which, path):
        if which == "a":
            self.a = path
            self.box_a.show(path)
        else:
            self.b = path
            self.box_b.show(path)
        self.set_status("")

    def _go(self):
        if not self.a or not self.b:
            return self.set_status("Choose both images first.", ERR)
        self.start_compare()

    def start_compare(self):
        pa, pb = self.a, self.b

        def work():
            arr_a, arr_b = analysis.load_rgb(pa), analysis.load_rgb(pb)
            cmp = analysis.compare_arrays(arr_a, arr_b)
            chart = analysis.histogram_image(arr_a, arr_b, dark=IS_DARK, bg=CARD)
            return cmp, chart

        def done(res):
            c, chart = res
            fmt = lambda v, f: "infinite (identical)" if v == float("inf") else f.format(v)
            self.values["psnr"].configure(text=fmt(c.psnr, "{:.2f} dB"))
            self.values["ssim"].configure(text=f"{c.ssim:.5f}")
            self.values["mse"].configure(text=f"{c.mse:.4f}")
            self.values["changed"].configure(text=f"{c.changed_pct:.2f}%")
            self.values["maxdiff"].configure(text=str(c.max_diff))
            self.values["ent_a"].configure(text=f"{c.entropy_a:.4f} bits/byte")
            self.values["ent_b"].configure(text=f"{c.entropy_b:.4f} bits/byte")
            self.verdict.configure(text=analysis.psnr_verdict(c.psnr))
            w = max(440, min(780, int(self.winfo_toplevel().winfo_width() * 0.42)))
            self._chart = ctk.CTkImage(chart, size=(w, int(chart.height * w / chart.width)))
            self.chart_label.configure(image=self._chart)
            self.chart_card.grid()
            if c.psnr < 20 and c.entropy_b > 7.9:
                self.set_status("Comparison done", OK,
                                detail="The compared image looks random (entropy "
                                       "close to 8), like encrypted data.")
            else:
                self.set_status("Comparison done", OK,
                                detail=analysis.psnr_verdict(c.psnr))

        self.run(work, done)


class DetectorPage(Page):
    def __init__(self, master, on_reveal=None):
        super().__init__(master, "Detector",
                         "Scan an image for hidden data (LSB steganography).",
                         howto="1. Drop or choose an image to check.   2. Click Scan.   A result is a hint, not proof.")
        self.path = None
        self._chart = None
        self.on_reveal = on_reveal
        bd = self.body
        bd.grid_columnconfigure((0, 1), weight=1, uniform="img")
        bd.grid_columnconfigure(2, weight=2, minsize=380)

        self.box = ImagePanel(bd, "Image to scan", "scan", height=150,
                              hint="Drop or click",
                              on_pick=self._choose, on_drop=self.set_input)
        self.box.grid(row=0, column=0, padx=(0, 8), sticky="nsew")
        self.plane = ImagePanel(bd, "LSB plane", "image", kind="output",
                                height=150, placeholder="Shown after\nscanning",
                                zone_icon="scan")
        self.plane.grid(row=0, column=1, padx=8, sticky="nsew")

        panel = card(bd)
        panel.grid(row=0, column=2, padx=(8, 0), sticky="nsew")
        panel.grid_columnconfigure(1, weight=1)
        card_title(panel, "scan", "Result").grid(
            row=0, column=0, columnspan=2, sticky="w", padx=18, pady=(14, 4))
        self.verdict = ctk.CTkLabel(panel, text="-", anchor="w", text_color=TEXT,
                                    font=ctk.CTkFont(size=18, weight="bold"))
        self.verdict.grid(row=1, column=0, columnspan=2, sticky="w", padx=18,
                          pady=(0, 4))
        self.values = _result_rows(
            panel, [("score", "Chi-square score"), ("sig", "Bongkob header"),
                    ("size", "Estimated hidden data")], start=2)
        self.notes = ctk.CTkLabel(panel, text="", anchor="w", justify="left",
                                  wraplength=360, text_color=MUTED,
                                  font=ctk.CTkFont(size=12))
        self.notes.grid(row=5, column=0, columnspan=2, sticky="w",
                        padx=18, pady=(6, 14))

        btns = ctk.CTkFrame(bd, fg_color="transparent")
        btns.grid(row=1, column=0, columnspan=3, pady=(12, 8), sticky="w")
        self.choose = ghost_button(btns, "Choose image...", self._choose, width=160)
        self.choose.pack(side="left", padx=(0, 8))
        self.go = accent_button(btns, "Scan", self._go, "scan", width=130,
                                height=36)
        self.go.pack(side="left", padx=8)
        self.reveal_btn = ghost_button(btns, "Try to reveal...", self._reveal,
                                       width=160)          # shown after a hit
        self.buttons = [self.choose, self.go]

        self.chart_card = card(bd)
        self.chart_card.grid(row=2, column=0, columnspan=3, sticky="w")
        self.chart_card.grid_remove()               # shown after Scan
        card_title(self.chart_card, "chart", "Detection curve").pack(
            fill="x", padx=18, pady=(12, 0))
        self.chart_label = ctk.CTkLabel(self.chart_card, text="")
        self.chart_label.pack(padx=12, pady=(4, 12))

    def _choose(self):
        path = filedialog.askopenfilename(filetypes=IMAGE_TYPES)
        if path:
            self.set_input(path)

    def set_input(self, path):
        self.path = path
        self.box.show(path)
        self.plane.clear()
        self.reveal_btn.pack_forget()
        self.set_status("")

    def _go(self):
        if not self.path:
            return self.set_status("Choose an image first.", ERR)
        self.start_scan()

    def _reveal(self):
        if self.on_reveal and self.path:
            self.on_reveal(self.path)

    def start_scan(self):
        src = self.path

        def work():
            result, plane = detect.detect(src)
            return result, plane, detect.curve_image([("This image", result)],
                                                     dark=IS_DARK, bg=CARD)

        def done(res):
            d, plane, chart = res
            color = ERR if d.signature else {"likely": ERR, "suspicious": WARN,
                                             "none": OK}[d.verdict]
            self.verdict.configure(text=detect.verdict_text(d), text_color=color)
            self.values["score"].configure(text=f"{d.score:.3f}  (1.0 = very likely)")
            self.values["sig"].configure(
                text=f"found, {d.signature_bytes} bytes" if d.signature else "not found")
            self.values["size"].configure(
                text=f"about {d.estimated_bytes} bytes" if d.estimated_bytes else "-")
            notes = list(d.notes)
            if d.signature and d.score < 0.5:
                notes.insert(0, "Found by the header signature. The chi-square "
                                "test did not detect it (the message is short).")
            self.notes.configure(text="\n".join(notes))
            self.plane.show_image(plane, "LSB bits as an image")
            w = max(420, min(600, int(self.winfo_toplevel().winfo_width() * 0.32)))
            self._chart = ctk.CTkImage(chart, size=(w, int(chart.height * w / chart.width)))
            self.chart_label.configure(image=self._chart)
            self.chart_card.grid()
            if d.signature or d.verdict != "none":
                self.reveal_btn.pack(side="left", padx=8)
            else:
                self.reveal_btn.pack_forget()
            self.set_status("Scan finished", OK, detail="This is a hint, not proof.")

        self.run(work, done)


# ----------------------------------------------------------------- app
if HAS_DND:
    class _Root(ctk.CTk, TkinterDnD.DnDWrapper):
        """CustomTkinter window that also accepts dropped files."""

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.TkdndVersion = TkinterDnD._require(self)
else:
    _Root = ctk.CTk


class App(_Root):
    NAV = [("Encrypt / Decrypt", EncryptPage, "lock"),
           ("Hide Message", HidePage, "eye-off"),
           ("Reveal Message", RevealPage, "eye"),
           ("Analysis", AnalysisPage, "chart"),
           ("Detector", DetectorPage, "scan")]

    def __init__(self, launch=None):
        global HAS_DND
        try:
            super().__init__()
        except Exception:               # drag and drop library failed to load
            HAS_DND = False
            ctk.CTk.__init__(self)
        settings = load_settings()
        self.theme = settings.get("theme", "dark")
        if self.theme not in PALETTES:
            self.theme = "dark"
        self.tips = bool(settings.get("tips", True))
        apply_palette(self.theme)
        ctk.set_appearance_mode(self.theme)
        ctk.set_default_color_theme("blue")
        self.title("Bongkob")
        self.geometry("1200x940")
        self.minsize(1040, 930)
        self.grid_columnconfigure(2, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self.current = "Encrypt / Decrypt"
        self._build()
        if launch:
            self.after(150, lambda: self.handle_launch(*launch))

    # -- layout (called again when the theme changes)
    def _build(self):
        for w in self.winfo_children():
            w.destroy()
        self.configure(fg_color=BG)
        Page.tips_visible = self.tips

        side = ctk.CTkFrame(self, width=236, corner_radius=0, fg_color=SIDEBAR)
        side.grid(row=0, column=0, sticky="nsw")
        side.grid_propagate(False)
        ctk.CTkFrame(self, width=1, corner_radius=0, fg_color=BORDER).grid(
            row=0, column=1, sticky="ns")

        ctk.CTkLabel(side, text="Bongkob", text_color=ACCENT_TEXT,
                     font=ctk.CTkFont(size=28, weight="bold")).pack(
            pady=(28, 0), padx=22, anchor="w")
        ctk.CTkLabel(side, text="Hide it. Protect it. Find it.",
                     text_color=MUTED, font=ctk.CTkFont(size=11)).pack(
            padx=22, pady=(0, 22), anchor="w")
        ctk.CTkFrame(side, height=1, corner_radius=0, fg_color=BORDER).pack(
            fill="x", pady=(0, 14))

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=0, column=2, sticky="nsew", padx=32, pady=(26, 18))
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(0, weight=1)

        self.pages, self.nav = {}, {}
        for name, cls, ic in self.NAV:
            page = cls(content)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[name] = page
            row = ctk.CTkFrame(side, fg_color="transparent")
            row.pack(fill="x", padx=(0, 12), pady=2)
            bar = ctk.CTkFrame(row, width=3, height=24, corner_radius=2,
                               fg_color="transparent")
            bar.pack(side="left", padx=(0, 9))
            btn = ctk.CTkButton(
                row, text="  " + name, image=icon(ic, MUTED, 18),
                compound="left", anchor="w", height=42, corner_radius=10,
                fg_color="transparent", hover_color=HOVER_BG, text_color=MUTED,
                font=ctk.CTkFont(size=14),
                command=lambda n=name: self.show(n))
            btn.pack(side="left", fill="x", expand=True)
            self.nav[name] = (btn, bar, ic)
        self.pages["Detector"].on_reveal = self.open_in_reveal

        # bottom of the sidebar: switches + privacy note
        ctk.CTkLabel(side, text="Everything runs on your computer.",
                     text_color=MUTED, font=ctk.CTkFont(size=11)).pack(
            side="bottom", pady=(4, 16), padx=22, anchor="w")
        self.sw_theme = self._switch_row(
            side, "sun" if not IS_DARK else "moon", "Light mode",
            not IS_DARK, self._toggle_theme)
        self.sw_tips = self._switch_row(
            side, "info", "How-to tips", self.tips, self._toggle_tips)
        self.show(self.current)

    def _switch_row(self, parent, icon_name, text, on, command):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(side="bottom", fill="x", padx=22, pady=4)
        ctk.CTkLabel(row, image=icon(icon_name, MUTED, 16), text="").pack(
            side="left", padx=(0, 8))
        sw = ctk.CTkSwitch(
            row, text=text, command=command, text_color=MUTED,
            font=ctk.CTkFont(size=12), progress_color=ACCENT,
            fg_color=BORDER_DASH, button_color="#ffffff",
            button_hover_color="#f1ecff", switch_width=36, switch_height=18)
        sw.pack(side="left")
        if on:
            sw.select()
        return sw

    # -- theme and tips
    def _snapshot(self):
        """Remember the loaded images and the typed message (not passwords)."""
        p = self.pages
        return {"enc": p["Encrypt / Decrypt"].path, "hide": p["Hide Message"].path,
                "msg": p["Hide Message"].msg.get("1.0", "end-1c"),
                "rev": p["Reveal Message"].path, "a": p["Analysis"].a,
                "b": p["Analysis"].b, "det": p["Detector"].path}

    def _restore(self, k):
        p = self.pages
        try:
            if k["enc"]:
                p["Encrypt / Decrypt"].set_input(k["enc"])
            if k["hide"]:
                p["Hide Message"].set_cover(k["hide"])
            if k["msg"]:
                p["Hide Message"].msg.insert("1.0", k["msg"])
                p["Hide Message"]._counter()
            if k["rev"]:
                p["Reveal Message"].set_input(k["rev"])
            if k["a"]:
                p["Analysis"].set_image("a", k["a"])
            if k["b"]:
                p["Analysis"].set_image("b", k["b"])
            if k["det"]:
                p["Detector"].set_input(k["det"])
        except Exception:
            pass                      # the files may have been moved

    def _toggle_theme(self):
        self.theme = "light" if self.sw_theme.get() else "dark"
        save_settings(theme=self.theme)
        keep = self._snapshot()
        apply_palette(self.theme)
        ctk.set_appearance_mode(self.theme)
        self._build()
        self._restore(keep)

    def _toggle_tips(self):
        self.tips = bool(self.sw_tips.get())
        save_settings(tips=self.tips)
        Page.tips_visible = self.tips
        for page in self.pages.values():
            page.set_tip_visible(self.tips)

    def handle_launch(self, mode, path):
        """Started by SecureChat:
        --prepare FILE  a file the user wants to protect and then send
        --open FILE     a file that was received (open the right page)"""
        p = self.pages
        enc = p["Encrypt / Decrypt"]
        if not os.path.isfile(path):
            self.show("Encrypt / Decrypt")
            return enc.set_status("The file from SecureChat was not found.", ERR)
        if mode == "prepare":
            enc.action.set("Encrypt")
            enc._switch()
            enc.set_input(path)
            p["Hide Message"].set_cover(path)
            self.show("Encrypt / Decrypt")
            return enc.set_status(
                "Opened from SecureChat. Encrypt it here, or use Hide Message, "
                "then click Send with SecureChat.")
        kind = share.classify_file(path)
        if kind in ("file-encrypted", "pixel-encrypted"):
            enc.action.set("Decrypt")
            enc._switch()
            enc.set_input(path)
            self.show("Encrypt / Decrypt")
            enc.set_status("Received from SecureChat. Enter the password to "
                           "decrypt it.")
        elif kind == "stego":
            p["Reveal Message"].set_input(path)
            self.show("Reveal Message")
            p["Reveal Message"].set_status(
                "Received from SecureChat. Enter the password to read the message.")
            p["Reveal Message"].pw.entry.focus()
        elif kind == "image":
            p["Detector"].set_input(path)
            self.show("Detector")
            p["Detector"].set_status("This image has no Bongkob message. "
                                     "You can scan it here.")
        else:
            self.show("Encrypt / Decrypt")
            enc.set_status("This is not an image or a Bongkob file.", ERR)

    def open_in_reveal(self, path):
        """Used by the Detector: open an image on the Reveal page."""
        page = self.pages["Reveal Message"]
        page.set_input(path)
        self.show("Reveal Message")
        page.pw.entry.focus()

    def show(self, name):
        self.current = name
        self.pages[name].tkraise()
        for n, (btn, bar, ic) in self.nav.items():
            on = n == name
            btn.configure(
                fg_color=ACTIVE_BG if on else "transparent",
                hover_color=ACTIVE_BG if on else HOVER_BG,
                text_color=ACCENT_TEXT if on else MUTED,
                image=icon(ic, ACCENT_TEXT if on else MUTED, 18))
            bar.configure(fg_color=ACCENT if on else "transparent")


def selftest(result_file="selftest_result.txt"):
    """Check that every part works (useful to test a packaged .exe).
    Run:  Bongkob.exe --selftest   then open selftest_result.txt"""
    import tempfile
    import traceback

    try:
        with tempfile.TemporaryDirectory() as d:
            p = lambda n: os.path.join(d, n)
            analysis.make_test_image(128).save(p("c.png"))
            secure.hide_secret(p("c.png"), "hello", "pw", p("s.png"))
            assert secure.reveal_secret(p("s.png"), "pw") == "hello"
            imgcrypt.encrypt_file(p("c.png"), p("a.bkob"), "pw")
            imgcrypt.decrypt_file(p("a.bkob"), p("a.png"), "pw")
            imgcrypt.scramble_image(p("c.png"), p("b.png"), "pw")
            imgcrypt.unscramble_image(p("b.png"), p("b2.png"), "pw")
            cmp = analysis.compare(p("c.png"), p("s.png"))     # needs scikit-image
            analysis.histogram_image(analysis.load_rgb(p("c.png")),
                                     analysis.load_rgb(p("s.png")))  # matplotlib
            det, _ = detect.detect(p("s.png"))                  # needs scipy
            detect.curve_image([("x", det)])
        text = f"OK  psnr={cmp.psnr:.1f} dB  signature={det.signature}"
    except Exception:
        text = "FAILED\n" + traceback.format_exc()
    with open(result_file, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    return text.startswith("OK")


def parse_launch(argv):
    """--prepare FILE or --open FILE  ->  ("prepare" | "open", FILE)"""
    for flag in ("--prepare", "--open"):
        if flag in argv:
            i = argv.index(flag)
            if i + 1 < len(argv):
                return flag[2:], argv[i + 1]
    return None


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(0 if selftest() else 1)
    App(parse_launch(sys.argv[1:])).mainloop()
