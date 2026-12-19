"""Bongkob desktop app (CustomTkinter).

Run:  python app.py

This file is only the UI. All the real work is done by the core in the
`bongkob` package (stego.py, crypto.py, secure.py, imgcrypt.py).
"""
import os
import queue
import threading
from tkinter import filedialog

import customtkinter as ctk
from PIL import Image, UnidentifiedImageError

from bongkob import analysis, crypto, imgcrypt, secure, stego

PREVIEW = 230
OK, ERR, INFO = "#3fb950", "#f85149", "gray70"
IMAGE_TYPES = [("Images", "*.png *.jpg *.jpeg *.bmp *.webp"), ("All files", "*.*")]
EXT_BY_FORMAT = {"PNG": ".png", "JPEG": ".jpg", "BMP": ".bmp",
                 "WEBP": ".webp", "GIF": ".gif"}
SAME_EXT = {"JPEG": (".jpg", ".jpeg")}


# ----------------------------------------------------------------- helpers
def load_preview(path, size=PREVIEW):
    """Return a CTkImage thumbnail, or None if the file is not an image."""
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
        im.thumbnail((size, size))
        return ctk.CTkImage(light_image=im, dark_image=im, size=im.size)
    except Exception:
        return None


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
class ImageBox(ctk.CTkFrame):
    """A titled box that shows an image preview and a file name."""

    def __init__(self, master, title, placeholder="No image yet", size=PREVIEW):
        super().__init__(master, corner_radius=12)
        self.size = size
        self.placeholder = placeholder
        self._blank = ctk.CTkImage(Image.new("RGBA", (1, 1), (0, 0, 0, 0)),
                                   size=(1, 1))
        self._img = None
        ctk.CTkLabel(self, text=title,
                     font=ctk.CTkFont(size=13, weight="bold")).pack(pady=(10, 4))
        self.label = ctk.CTkLabel(
            self, text=placeholder, image=self._blank, width=size,
            height=size, corner_radius=8, text_color="gray60",
            fg_color=("gray85", "gray17"))
        self.label.pack(padx=12)
        self.caption = ctk.CTkLabel(self, text="", text_color="gray60",
                                    font=ctk.CTkFont(size=11),
                                    wraplength=size)
        self.caption.pack(pady=(4, 10))

    def show(self, path, not_image_text="Not an image\n(encrypted file)"):
        img = load_preview(path, self.size)
        self.caption.configure(text=os.path.basename(path))
        if img is None:
            self.clear(not_image_text, keep_caption=True)
            return
        self._img = img
        self.label.configure(image=img, text="")

    def clear(self, text=None, keep_caption=False):
        self._img = None
        self.label.configure(image=self._blank, text=text or self.placeholder)
        if not keep_caption:
            self.caption.configure(text="")


class PasswordField(ctk.CTkFrame):
    def __init__(self, master, placeholder="Password", toggle=True):
        super().__init__(master, fg_color="transparent")
        self.entry = ctk.CTkEntry(self, placeholder_text=placeholder,
                                  show="•", width=260)
        self.entry.pack(side="left")
        if toggle:
            self.check = ctk.CTkCheckBox(self, text="Show", width=70,
                                         command=self._toggle)
            self.check.pack(side="left", padx=(12, 0))

    def _toggle(self):
        self.entry.configure(show="" if self.check.get() else "•")

    def get(self):
        return self.entry.get()


# ----------------------------------------------------------------- pages
class Page(ctk.CTkFrame):
    """Base page: title, body area, progress bar and status line."""

    def __init__(self, master, title, subtitle):
        super().__init__(master, fg_color="transparent")
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(head, text=title, anchor="w",
                     font=ctk.CTkFont(size=22, weight="bold")).pack(fill="x")
        ctk.CTkLabel(head, text=subtitle, anchor="w",
                     text_color="gray60").pack(fill="x")
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=1, column=0, sticky="nsew", pady=(14, 0))
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.grid(row=2, column=0, sticky="ew", pady=(8, 0))
        foot.grid_columnconfigure(0, weight=1)
        self.progress = ctk.CTkProgressBar(foot, mode="indeterminate", height=6)
        self.status = ctk.CTkLabel(foot, text="", anchor="w", wraplength=680,
                                   justify="left")
        self.status.grid(row=1, column=0, sticky="ew")
        self._progress_row = foot
        self.buttons = []

    def set_status(self, text, color=INFO):
        self.status.configure(text=text, text_color=color)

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

    def run(self, work, done):
        """Run `work` in a thread so the window does not freeze."""
        self.busy(True)
        q = queue.Queue()

        def target():
            try:
                q.put((True, work()))
            except Exception as exc:       # shown to the user, not hidden
                q.put((False, exc))

        threading.Thread(target=target, daemon=True).start()
        self._poll(q, done)

    def _poll(self, q, done):
        try:
            ok, result = q.get_nowait()
        except queue.Empty:
            self.after(60, lambda: self._poll(q, done))
            return
        self.busy(False)
        if ok:
            done(result)
        else:
            self.set_status(friendly_error(result), ERR)


class EncryptPage(Page):
    def __init__(self, master):
        super().__init__(master, "Encrypt / Decrypt Image",
                         "Protect a whole image with a password.")
        self.path = None
        b = self.body
        b.grid_columnconfigure((0, 1), weight=1)

        self.action = ctk.CTkSegmentedButton(
            b, values=["Encrypt", "Decrypt"], command=self._switch)
        self.action.set("Encrypt")
        self.action.grid(row=0, column=0, columnspan=2, pady=(0, 12))

        self.input_box = ImageBox(b, "Input image")
        self.input_box.grid(row=1, column=0, padx=(0, 8), sticky="n")
        self.result_box = ImageBox(b, "Result")
        self.result_box.grid(row=1, column=1, padx=(8, 0), sticky="n")

        ctl = ctk.CTkFrame(b, fg_color="transparent")
        ctl.grid(row=2, column=0, columnspan=2, pady=(12, 0))
        self.choose = ctk.CTkButton(ctl, text="Choose file...", width=140,
                                    command=self._choose)
        self.choose.grid(row=0, column=0, pady=3, sticky="w")

        self.mode_row = ctk.CTkFrame(ctl, fg_color="transparent")
        self.mode_row.grid(row=1, column=0, pady=3, sticky="w")
        self.mode = ctk.CTkSegmentedButton(
            self.mode_row, values=["Mode A: Secure file", "Mode B: Noise image"],
            command=self._mode_hint)
        self.mode.set("Mode A: Secure file")
        self.mode.pack(anchor="w")
        self.hint = ctk.CTkLabel(self.mode_row, text="", text_color="gray60",
                                 anchor="w", justify="left", wraplength=520)
        self.hint.pack(anchor="w", pady=(2, 0))

        self.pw = PasswordField(ctl)
        self.pw.grid(row=2, column=0, pady=3, sticky="w")
        self.confirm = PasswordField(ctl, "Repeat password", toggle=False)
        self.confirm.grid(row=3, column=0, pady=3, sticky="w")
        self.go = ctk.CTkButton(ctl, text="Encrypt", width=140, height=36,
                                command=self._go)
        self.go.grid(row=4, column=0, pady=(8, 0), sticky="w")
        self.buttons = [self.choose, self.go]
        self._mode_hint()

    # -- ui state
    def _switch(self, _=None):
        encrypting = self.action.get() == "Encrypt"
        self.go.configure(text="Encrypt" if encrypting else "Decrypt")
        if encrypting:
            self.mode_row.grid()
            self.confirm.grid()
        else:
            self.mode_row.grid_remove()
            self.confirm.grid_remove()
        self.path = None
        self.input_box.clear()
        self.result_box.clear()
        self.set_status("")

    def _mode_hint(self, _=None):
        if self.mode.get().startswith("Mode A"):
            self.hint.configure(
                text="Most secure. Output is a .bkob file, not an image. "
                     "Decrypting gives back the exact same file.")
        else:
            self.hint.configure(
                text="Output is a PNG that looks like noise, so you can view it. "
                     "Keep it a PNG: resaving or screenshots break it.")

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
        base = os.path.splitext(os.path.basename(self.path))[0]
        if self.action.get() == "Encrypt":
            if pw != self.confirm.get():
                return self.set_status("Passwords do not match.", ERR)
            if self.mode.get().startswith("Mode A"):
                mode = "file"
                out = filedialog.asksaveasfilename(
                    initialfile=base + ".bkob", defaultextension=".bkob",
                    filetypes=[("Bongkob encrypted file", "*.bkob")])
            else:
                mode = "pixel"
                out = filedialog.asksaveasfilename(
                    initialfile=base + "_scrambled.png", defaultextension=".png",
                    filetypes=[("PNG image", "*.png")])
            if out:
                self.start_encrypt(mode, out, pw)
        else:
            out = filedialog.asksaveasfilename(
                initialfile=base + "_restored.png", defaultextension=".png",
                filetypes=[("All files", "*.*")])
            if out:
                self.start_decrypt(out, pw)

    def start_encrypt(self, mode, out, pw):
        src = self.path
        if os.path.abspath(src) == os.path.abspath(out):
            return self.set_status("Choose a different output file.", ERR)

        def work():
            if mode == "file":
                imgcrypt.encrypt_file(src, out, pw)
            else:
                imgcrypt.scramble_image(src, out, pw)
            return out

        def done(p):
            self.result_box.show(p, "Encrypted file\n(not an image)")
            self.set_status(f"Saved: {p}", OK)

        self.run(work, done)

    def start_decrypt(self, out, pw):
        src = self.path
        if os.path.abspath(src) == os.path.abspath(out):
            return self.set_status("Choose a different output file.", ERR)

        def work():
            if is_file_mode(src):
                imgcrypt.decrypt_file(src, out, pw)
                return fix_extension(out)
            imgcrypt.unscramble_image(src, out, pw)
            return out

        def done(p):
            self.result_box.show(p)
            self.set_status(f"Decrypted and saved: {p}", OK)

        self.run(work, done)


class HidePage(Page):
    def __init__(self, master):
        super().__init__(master, "Hide Message",
                         "Encrypt a secret message and hide it inside an image.")
        self.path = None
        self.max_bytes = None
        b = self.body
        b.grid_columnconfigure((0, 1), weight=1)

        self.cover_box = ImageBox(b, "Cover image (PNG, BMP or JPEG)")
        self.cover_box.grid(row=0, column=0, padx=(0, 8), sticky="n")
        self.result_box = ImageBox(b, "Stego image")
        self.result_box.grid(row=0, column=1, padx=(8, 0), sticky="n")

        ctl = ctk.CTkFrame(b, fg_color="transparent")
        ctl.grid(row=1, column=0, columnspan=2, pady=(12, 0))
        top = ctk.CTkFrame(ctl, fg_color="transparent")
        top.grid(row=0, column=0, sticky="w", pady=3)
        self.choose = ctk.CTkButton(top, text="Choose cover...", width=140,
                                    command=self._choose)
        self.choose.pack(side="left")
        self.capacity = ctk.CTkLabel(top, text="  Capacity: -",
                                     text_color="gray60")
        self.capacity.pack(side="left", padx=10)

        self.msg = ctk.CTkTextbox(ctl, width=520, height=90)
        self.msg.grid(row=1, column=0, pady=3)
        self.msg.bind("<KeyRelease>", self._counter)
        self.counter = ctk.CTkLabel(ctl, text="0 bytes", text_color="gray60",
                                    anchor="e")
        self.counter.grid(row=2, column=0, sticky="e")

        self.pw = PasswordField(ctl)
        self.pw.grid(row=3, column=0, pady=3, sticky="w")
        self.confirm = PasswordField(ctl, "Repeat password", toggle=False)
        self.confirm.grid(row=4, column=0, pady=3, sticky="w")
        self.go = ctk.CTkButton(ctl, text="Hide message", width=140, height=36,
                                command=self._go)
        self.go.grid(row=5, column=0, pady=(8, 0), sticky="w")
        self.buttons = [self.choose, self.go]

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
        self.capacity.configure(text=f"  Max message: {self.max_bytes} bytes")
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
            self.counter.configure(text=f"{n} bytes", text_color="gray60")
        else:
            over = n > self.max_bytes
            self.counter.configure(text=f"{n} / {self.max_bytes} bytes",
                                   text_color=ERR if over else "gray60")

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
        base = os.path.splitext(os.path.basename(self.path))[0]
        out = filedialog.asksaveasfilename(
            initialfile=base + "_stego.png", defaultextension=".png",
            filetypes=[("PNG image", "*.png")])
        if out:
            self.start_hide(text, pw, out)

    def start_hide(self, text, pw, out):
        src = self.path
        if os.path.abspath(src) == os.path.abspath(out):
            return self.set_status("Choose a different output file.", ERR)

        def work():
            secure.hide_secret(src, text, pw, out)
            return out

        def done(p):
            self.result_box.show(p)
            self.set_status(
                f"Saved: {p}\nShare it as a PNG file. Resizing, screenshots "
                "or JPEG conversion will destroy the hidden message.", OK)

        self.run(work, done)


class RevealPage(Page):
    def __init__(self, master):
        super().__init__(master, "Reveal Message",
                         "Read a hidden message from a Bongkob image.")
        self.path = None
        b = self.body
        b.grid_columnconfigure(0, weight=1)
        self.box = ImageBox(b, "Stego image")
        self.box.grid(row=0, column=0, sticky="n")

        ctl = ctk.CTkFrame(b, fg_color="transparent")
        ctl.grid(row=1, column=0, pady=(12, 0))
        self.choose = ctk.CTkButton(ctl, text="Choose image...", width=140,
                                    command=self._choose)
        self.choose.grid(row=0, column=0, pady=3, sticky="w")
        self.pw = PasswordField(ctl)
        self.pw.grid(row=1, column=0, pady=3, sticky="w")
        self.go = ctk.CTkButton(ctl, text="Reveal message", width=140,
                                height=36, command=self._go)
        self.go.grid(row=2, column=0, pady=(6, 6), sticky="w")
        self.out = ctk.CTkTextbox(ctl, width=520, height=100)
        self.out.grid(row=3, column=0, pady=3)
        self.out.configure(state="disabled")
        self.copy = ctk.CTkButton(ctl, text="Copy message", width=140,
                                  fg_color="gray30", hover_color="gray40",
                                  command=self._copy)
        self.copy.grid(row=4, column=0, pady=3, sticky="e")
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
            self.set_status("Message revealed.", OK)

        self.run(work, done)

    def _copy(self):
        text = self.out.get("1.0", "end-1c")
        if text:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.set_status("Copied to clipboard.", OK)


class AnalysisPage(Page):
    ROWS = [("psnr", "PSNR"), ("ssim", "SSIM"), ("mse", "MSE"),
            ("changed", "Values changed"), ("maxdiff", "Biggest change"),
            ("ent_a", "Entropy (original)"), ("ent_b", "Entropy (compared)")]

    def __init__(self, master):
        super().__init__(master, "Analysis",
                         "Compare two images: quality, histograms and randomness.")
        self.a = self.b = None
        self._chart = None
        bd = self.body
        bd.grid_columnconfigure(2, weight=1)

        self.box_a = ImageBox(bd, "Original", size=150)
        self.box_a.grid(row=0, column=0, padx=(0, 8), sticky="n")
        self.box_b = ImageBox(bd, "Compared image", size=150)
        self.box_b.grid(row=0, column=1, padx=8, sticky="n")

        panel = ctk.CTkFrame(bd, corner_radius=12)
        panel.grid(row=0, column=2, padx=(8, 0), sticky="nsew")
        ctk.CTkLabel(panel, text="Results",
                     font=ctk.CTkFont(size=13, weight="bold")).grid(
            row=0, column=0, columnspan=2, pady=(10, 4))
        self.values = {}
        for i, (key, title) in enumerate(self.ROWS, start=1):
            ctk.CTkLabel(panel, text=title, anchor="w",
                         text_color="gray60").grid(row=i, column=0, sticky="w",
                                                   padx=(16, 12), pady=1)
            lab = ctk.CTkLabel(panel, text="-", anchor="w",
                               font=ctk.CTkFont(weight="bold"))
            lab.grid(row=i, column=1, sticky="w", pady=1)
            self.values[key] = lab
        self.verdict = ctk.CTkLabel(panel, text="", anchor="w", justify="left",
                                    wraplength=330, text_color="gray70")
        self.verdict.grid(row=len(self.ROWS) + 1, column=0, columnspan=2,
                          sticky="w", padx=16, pady=(6, 10))

        btns = ctk.CTkFrame(bd, fg_color="transparent")
        btns.grid(row=1, column=0, columnspan=3, pady=(10, 6), sticky="w")
        self.choose_a = ctk.CTkButton(btns, text="Choose original...", width=150,
                                      command=lambda: self._choose("a"))
        self.choose_a.pack(side="left", padx=(0, 8))
        self.choose_b = ctk.CTkButton(btns, text="Choose compared...", width=150,
                                      command=lambda: self._choose("b"))
        self.choose_b.pack(side="left", padx=8)
        self.go = ctk.CTkButton(btns, text="Compare", width=120, command=self._go)
        self.go.pack(side="left", padx=8)
        self.buttons = [self.choose_a, self.choose_b, self.go]

        self.chart_label = ctk.CTkLabel(bd, text="")
        self.chart_label.grid(row=2, column=0, columnspan=3, sticky="w")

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
            chart = analysis.histogram_image(arr_a, arr_b)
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
            w = 700
            self._chart = ctk.CTkImage(chart, size=(w, int(chart.height * w / chart.width)))
            self.chart_label.configure(image=self._chart)
            self.set_status("Done. Entropy close to 8 means the data looks random.", OK)

        self.run(work, done)


# ----------------------------------------------------------------- app
class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title("Bongkob")
        self.geometry("1020x760")
        self.minsize(940, 700)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        side = ctk.CTkFrame(self, width=210, corner_radius=0)
        side.grid(row=0, column=0, sticky="nsw")
        side.grid_propagate(False)
        ctk.CTkLabel(side, text="Bongkob",
                     font=ctk.CTkFont(size=26, weight="bold")).pack(
            pady=(26, 0), padx=20, anchor="w")
        ctk.CTkLabel(side, text="Hide it. Protect it. Find it.",
                     text_color="gray60", font=ctk.CTkFont(size=11)).pack(
            padx=20, pady=(0, 22), anchor="w")

        content = ctk.CTkFrame(self, fg_color="transparent")
        content.grid(row=0, column=1, sticky="nsew", padx=24, pady=20)
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(0, weight=1)

        self.pages, self.nav = {}, {}
        for name, cls in [("Encrypt / Decrypt", EncryptPage),
                          ("Hide Message", HidePage),
                          ("Reveal Message", RevealPage),
                          ("Analysis", AnalysisPage)]:
            page = cls(content)
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[name] = page
            btn = ctk.CTkButton(side, text=name, anchor="w", height=38,
                                fg_color="transparent",
                                text_color=("gray10", "gray90"),
                                hover_color=("gray75", "gray25"),
                                command=lambda n=name: self.show(n))
            btn.pack(fill="x", padx=12, pady=2)
            self.nav[name] = btn
        for name in ("Detector (soon)",):
            ctk.CTkButton(side, text=name, anchor="w", height=38,
                          fg_color="transparent", state="disabled",
                          text_color_disabled="gray40").pack(
                fill="x", padx=12, pady=2)
        self.show("Encrypt / Decrypt")

    def show(self, name):
        self.pages[name].tkraise()
        for n, btn in self.nav.items():
            btn.configure(fg_color=("gray75", "gray25") if n == name
                          else "transparent")


if __name__ == "__main__":
    App().mainloop()
