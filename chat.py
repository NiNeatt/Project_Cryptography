# chat.py
# Install:  pip install customtkinter sounddevice

import io
import os
import sys
import json
import wave
import tempfile
import subprocess
import time
import base64
import socket
import threading
import queue
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

# Voice messages need sounddevice (pip install sounddevice).
try:
    import sounddevice
except Exception:
    sounddevice = None

# winsound plays .wav files on Windows
try:
    import winsound
except ImportError:
    winsound = None

from securechat_crypto import (
    make_keypair,
    public_key_to_hex,
    make_shared_key,
    encrypt_bytes,
    decrypt_bytes,
)

PORT = 5000
RECEIVED_FOLDER = "received"
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB
RISKY_FILES = (".exe", ".bat", ".cmd", ".com", ".msi", ".scr", ".ps1", ".vbs", ".js", ".jar", ".lnk", ".hta", ".py")
BONGKOB_FOLDER = "BongKob"   # my teammate's project, in a folder next to chat.py
VOICE_RATE = 16000        # samples per second
MAX_VOICE_SECONDS = 150   # 150 seconds is about 4.8 MB, so it fits in the 5 MB limit

# Colors
SIDEBAR_COLOR = "#ffffff"
SELECTED_COLOR = "#3390ec"
CHAT_BACKGROUND = "#cfe0bf"
MY_BUBBLE = "#e6f7c9"
THEIR_BUBBLE = "#ffffff"
BAR_COLOR = "#ffffff"
ME_COLOR = "#1d2b53"   # dark navy, not used by any other avatar
AVATAR_COLORS = ["#e17076", "#7bc862", "#e5ca77", "#65aadd", "#a695e7", "#ee7aae", "#6ec9cb", "#faa774"]


def color_for(name):
    total = 0
    for letter in name:
        total = total + ord(letter)
    return AVATAR_COLORS[total % len(AVATAR_COLORS)]


def wav_length_text(path):
    try:
        with wave.open(path, "rb") as w:
            seconds = int(w.getnframes() / w.getframerate())
    except (wave.Error, OSError, EOFError):
        return "?"
    return str(seconds // 60) + ":" + str(seconds % 60).zfill(2)


def file_description(filename, path):
    if filename.startswith("voice_") and filename.lower().endswith(".wav"):
        return "Voice message (" + wav_length_text(path) + ")"
    return "File: " + filename


def make_avatar(parent, name, size, is_me=False):
    if is_me:
        circle = ctk.CTkFrame(parent, width=size, height=size, corner_radius=size // 2,
                              fg_color=ME_COLOR, border_width=3, border_color=SELECTED_COLOR)
    else:
        circle = ctk.CTkFrame(parent, width=size, height=size, corner_radius=size // 2,
                              fg_color=color_for(name))
    circle.pack_propagate(False)
    letter = ctk.CTkLabel(circle, text=name[0].upper(), text_color="white", width=0,
                          fg_color="transparent",
                          font=ctk.CTkFont(size=int(size * 0.42), weight="bold"))
    letter.place(relx=0.5, rely=0.5, anchor="center")
    circle.letter_label = letter
    return circle


class ModernChatApp:
    def __init__(self, window):
        self.window = window
        self.window.title("SecureChat")
        self.window.geometry("1000x640")
        self.window.minsize(800, 500)

        # Keys and people
        self.my_name = ""
        self.private_key = None
        self.public_hex = ""
        self.peers = {}         # name -> public key (hex text)
        self.shared_keys = {}   # name -> AES key
        self.chat_logs = {}     # name -> list of messages
        self.unread = {}        # name -> number of new messages
        self.current_peer = None
        self.photo_refs = []    # keep pictures alive so they stay visible

        # BongKob tool (opens in its own window)
        self.bongkob_process = None
        self.bongkob_log = None

        self.pending = None
        self.pending_bar = None

        # Voice playing
        self.playing_path = None
        self.playing_button = None
        self.play_timer = None

        # Voice recording
        self.recording = False
        self.voice_stream = None
        self.voice_chunks = []
        self.voice_peer = None
        self.voice_start = 0
        self.voice_timer = None

        # Network
        self.sock = None
        self.incoming = queue.Queue()  # the network thread puts messages here
        self.after_id = None

        self.login_frame = None
        self.main_frame = None
        self.build_login_screen()

        self.window.protocol("WM_DELETE_WINDOW", self.on_close)

    #  Login screen 

    def build_login_screen(self):
        self.login_frame = ctk.CTkFrame(self.window, fg_color="transparent")
        self.login_frame.pack(fill="both", expand=True)

        box = ctk.CTkFrame(self.login_frame, corner_radius=16, fg_color="#ffffff")
        box.place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(box, text="SecureChat", font=ctk.CTkFont(size=28, weight="bold"),
                     text_color="#1c1c1c").pack(padx=60, pady=(35, 0))
        ctk.CTkLabel(box, text="End-to-end encrypted chat",
                     text_color="#707579").pack(pady=(0, 20))

        self.name_entry = ctk.CTkEntry(box, width=260, height=40, placeholder_text="Your name")
        self.name_entry.pack(pady=6)
        self.server_entry = ctk.CTkEntry(box, width=260, height=40, placeholder_text="Server address")
        self.server_entry.insert(0, "127.0.0.1")
        self.server_entry.pack(pady=6)

        ctk.CTkButton(box, text="Connect", width=260, height=40, command=self.connect).pack(pady=(14, 6))

        self.login_message = ctk.CTkLabel(box, text="", text_color="#d33b3b")
        self.login_message.pack(pady=(0, 25))

        self.name_entry.bind("<Return>", lambda event: self.connect())
        self.server_entry.bind("<Return>", lambda event: self.connect())

    def connect(self):
        name = self.name_entry.get().strip()
        host = self.server_entry.get().strip()

        if name == "":
            self.login_message.configure(text="Please type your name.")
            return
        if host == "":
            host = "127.0.0.1"

        # Make my key pair. The private key stays in this program.
        self.private_key, public_key = make_keypair()
        self.public_hex = public_key_to_hex(public_key)
        self.my_name = name

        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.settimeout(5)
            self.sock.connect((host, PORT))
            self.sock.settimeout(None)
        except OSError:
            self.login_message.configure(text="Cannot connect. Is the server running?")
            self.sock = None
            return

        self.send_json({"type": "join", "name": self.my_name, "pubkey": self.public_hex})

        thread = threading.Thread(target=self.listen_to_server, daemon=True)
        thread.start()

        self.login_frame.destroy()
        self.build_main_screen()
        self.check_incoming()

    #  Main screen 

    def build_main_screen(self):
        self.main_frame = ctk.CTkFrame(self.window, fg_color="transparent", corner_radius=0)
        self.main_frame.pack(fill="both", expand=True)
        self.main_frame.grid_columnconfigure(1, weight=1)
        self.main_frame.grid_rowconfigure(0, weight=1)

        #  Left side: list of chats 
        sidebar = ctk.CTkFrame(self.main_frame, width=300, corner_radius=0, fg_color=SIDEBAR_COLOR)
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.pack_propagate(False)

        # User profile 
        top = ctk.CTkFrame(sidebar, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(14, 10))
        make_avatar(top, self.my_name, 44, is_me=True).pack(side="left")
        names = ctk.CTkFrame(top, fg_color="transparent")
        names.pack(side="left", padx=10)
        ctk.CTkLabel(names, text=self.my_name, font=ctk.CTkFont(size=16, weight="bold"),
                     text_color="#1c1c1c", anchor="w").pack(anchor="w")
        
        ctk.CTkFrame(sidebar, height=1, corner_radius=0, fg_color="#e6e9ec").pack(fill="x")

        self.contact_list = ctk.CTkScrollableFrame(sidebar, fg_color=SIDEBAR_COLOR, corner_radius=0)
        self.contact_list.pack(fill="both", expand=True)

        # Right side
        right = ctk.CTkFrame(self.main_frame, corner_radius=0, fg_color=CHAT_BACKGROUND)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(1, weight=1)
        right.grid_columnconfigure(0, weight=1)

        # Header
        self.header = ctk.CTkFrame(right, height=62, corner_radius=0, fg_color=BAR_COLOR)
        self.header.grid(row=0, column=0, sticky="ew")
        self.header.pack_propagate(False)
        self.header_left = ctk.CTkFrame(self.header, fg_color="transparent")
        self.header_left.pack(side="left", padx=14)

        # Messages
        self.message_area = ctk.CTkScrollableFrame(right, fg_color=CHAT_BACKGROUND, corner_radius=0)
        self.message_area.grid(row=1, column=0, sticky="nsew")

        # Shows the file or voice message that is waiting for the Send button
        self.pending_bar = ctk.CTkFrame(right, height=44, corner_radius=0, fg_color="#eef3e8")
        self.pending_bar.grid(row=2, column=0, sticky="ew")
        self.pending_bar.pack_propagate(False)
        self.pending_bar.grid_remove()

        # Bottom bar
        bar = ctk.CTkFrame(right, height=62, corner_radius=0, fg_color=BAR_COLOR)
        bar.grid(row=3, column=0, sticky="ew")
        ctk.CTkButton(bar, text="File", width=60, height=38, fg_color="transparent",
                      text_color=SELECTED_COLOR, hover_color="#e8f1fb",
                      command=self.file_choice).pack(side="left", padx=(10, 0), pady=12)
        self.voice_button = ctk.CTkButton(bar, text="Voice", width=60, height=38,
                                          fg_color="transparent", text_color=SELECTED_COLOR,
                                          hover_color="#e8f1fb", command=self.toggle_voice)
        self.voice_button.pack(side="left", padx=(0, 4), pady=12)
        self.message_entry = ctk.CTkEntry(bar, height=38, border_width=0, fg_color="#f1f3f4",
                                          placeholder_text="Write a message...")
        self.message_entry.pack(side="left", fill="x", expand=True, pady=12)
        self.message_entry.bind("<Return>", lambda event: self.send_text())
        ctk.CTkButton(bar, text="Send", width=70, height=38, command=self.send_text).pack(
            side="left", padx=10, pady=12)

        self.status_label = ctk.CTkLabel(right, text="Connected.", text_color="#4a5d3d",
                                         font=ctk.CTkFont(size=11), anchor="w")
        self.status_label.grid(row=4, column=0, sticky="ew", padx=10)

        self.update_header()
        self.show_chat()
        self.refresh_contacts()

    # Network

    def send_json(self, data):
        line = json.dumps(data) + "\n"
        self.sock.sendall(line.encode("utf-8"))

    def listen_to_server(self):
        try:
            reader = self.sock.makefile("r", encoding="utf-8")
            for line in reader:
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                self.incoming.put(message)
        except OSError:
            pass
        self.incoming.put({"type": "disconnected"})

    def check_incoming(self):
        # Look at the queue 10 times a second
        while True:
            try:
                message = self.incoming.get_nowait()
            except queue.Empty:
                break
            self.handle_incoming(message)
        self.after_id = self.window.after(100, self.check_incoming)

    # ---------------- Keys ----------------

    def get_key_for(self, name):
        if name not in self.peers:
            return None
        if name not in self.shared_keys:
            self.shared_keys[name] = make_shared_key(self.private_key, self.peers[name])
        return self.shared_keys[name]

    # Receiving 

    def handle_incoming(self, message):
        message_type = message.get("type")

        if message_type == "users":
            for person in message["users"]:
                self.peers[person["name"]] = person["pubkey"]
            self.refresh_contacts()

        elif message_type == "user_joined":
            self.peers[message["name"]] = message["pubkey"]
            self.refresh_contacts()
            self.update_header()
            self.set_status(message["name"] + " joined")

        elif message_type == "user_left":
            name = message["name"]
            self.peers.pop(name, None)
            self.shared_keys.pop(name, None)
            self.refresh_contacts()
            self.update_header()
            self.set_status(name + " left")

        elif message_type == "msg" or message_type == "image":
            self.handle_locked_data(message)

        elif message_type == "error":
            self.set_status("Server: " + message["text"])

        elif message_type == "disconnected":
            self.set_status("Disconnected from the server.")
            messagebox.showwarning("SecureChat", "Disconnected from the server.")

    def handle_locked_data(self, message):
        sender = message["from"]
        key = self.get_key_for(sender)
        if key is None:
            self.set_status("Message from unknown user: " + sender)
            return

        nonce = base64.b64decode(message["nonce"])
        locked = base64.b64decode(message["data"])

        data = decrypt_bytes(key, nonce, locked, sender + "->" + self.my_name)
        if data is None:
            self.add_message(sender, "system", "Could not unlock this (changed or wrong key)")
            return

        if message["type"] == "msg":
            self.add_message(sender, "them", data.decode("utf-8"))
        else:
            # Only keep the file name so nobody can write outside our folder
            safe_name = os.path.basename(message.get("filename", "file.bin"))
            if safe_name == "":
                safe_name = "file.bin"
            os.makedirs(RECEIVED_FOLDER, exist_ok=True)
            save_path = os.path.join(RECEIVED_FOLDER, sender + "_" + safe_name)
            with open(save_path, "wb") as f:
                f.write(data)
            self.add_message(sender, "them", file_description(safe_name, save_path), path=save_path)

    # Sending

    def send_text(self):
        text = self.message_entry.get().strip()
        has_attachment = self.pending is not None and self.pending["peer"] == self.current_peer
        if text == "" and not has_attachment:
            return
        if not self.check_peer_ready():
            return

        # The file or voice message is sent first, then the text
        if has_attachment:
            self.send_pending()
        if text == "":
            return

        key = self.get_key_for(self.current_peer)
        extra_info = self.my_name + "->" + self.current_peer
        nonce, locked = encrypt_bytes(key, text.encode("utf-8"), extra_info)
        locked_text = base64.b64encode(locked).decode()

        self.send_json({
            "type": "msg",
            "to": self.current_peer,
            "nonce": base64.b64encode(nonce).decode(),
            "data": locked_text,
        })

        self.add_message(self.current_peer, "me", text)
        self.message_entry.delete(0, tk.END)

    def send_file_bytes(self, peer, file_bytes, filename, show_path):
        # Lock the bytes with the key of this person and send them
        key = self.get_key_for(peer)
        extra_info = self.my_name + "->" + peer
        nonce, locked = encrypt_bytes(key, file_bytes, extra_info)

        self.send_json({
            "type": "image",
            "to": peer,
            "filename": filename,
            "nonce": base64.b64encode(nonce).decode(),
            "data": base64.b64encode(locked).decode(),
        })
        self.add_message(peer, "me", file_description(filename, show_path), path=show_path)

    def file_choice(self):
        # Ask: send a file normally, or use the BongKob tool first
        dialog = ctk.CTkToplevel(self.window)
        dialog.title("Send a file")
        dialog.resizable(False, False)
        dialog.transient(self.window)

        width, height = 380, 300
        x = self.window.winfo_x() + (self.window.winfo_width() - width) // 2
        y = self.window.winfo_y() + (self.window.winfo_height() - height) // 2
        dialog.geometry(str(width) + "x" + str(height) + "+" + str(x) + "+" + str(y))

        ctk.CTkLabel(dialog, text="How do you want to send?",
                     font=ctk.CTkFont(size=17, weight="bold")).pack(pady=(22, 14))

        ctk.CTkButton(dialog, text="Send normally", width=300, height=40,
                      command=lambda: self.after_choice(dialog, self.send_file)).pack()
        ctk.CTkLabel(dialog, text="Choose a file. SecureChat locks it end to end.",
                     text_color="#707579", font=ctk.CTkFont(size=12)).pack(pady=(4, 16))

        ctk.CTkButton(dialog, text="Use BongKob tool", width=300, height=40,
                      fg_color="#6a4fb3", hover_color="#563f94",
                      command=lambda: self.after_choice(dialog, self.open_bongkob)).pack()
        ctk.CTkLabel(dialog, text="Encrypt an image, hide a secret message,\nor check an image first.",
                     text_color="#707579", font=ctk.CTkFont(size=12), justify="center").pack(pady=(4, 12))

        ctk.CTkButton(dialog, text="Cancel", width=100, height=30, fg_color="transparent",
                      text_color="#707579", hover_color="#eeeeee",
                      command=dialog.destroy).pack()

        # The window must be visible before it can take the focus
        dialog.after(150, lambda: self.focus_dialog(dialog))

    def focus_dialog(self, dialog):
        try:
            dialog.lift()
            dialog.focus()
            dialog.grab_set()
        except tk.TclError:
            pass   # the dialog was already closed

    def after_choice(self, dialog, action):
        dialog.destroy()
        action()

    def open_bongkob(self):
        # Start the BongKob tool of my teammate as a separate program
        here = os.path.dirname(os.path.abspath(__file__))
        folder = os.path.join(here, BONGKOB_FOLDER)
        app_file = os.path.join(folder, "app.py")

        if not os.path.isfile(app_file):
            messagebox.showinfo("SecureChat",
                                "BongKob was not found.\n\n"
                                "Put the BongKob project in a folder named " + BONGKOB_FOLDER +
                                " next to chat.py:\n" + folder)
            return

        if self.bongkob_process is not None and self.bongkob_process.poll() is None:
            self.set_status("BongKob is already open.")
            return

        try:
            self.bongkob_log = tempfile.TemporaryFile()
            self.bongkob_process = subprocess.Popen([sys.executable, app_file], cwd=folder,
                                                    stderr=self.bongkob_log)
        except OSError as error:
            messagebox.showwarning("SecureChat", "Cannot start BongKob:\n" + str(error))
            return

        self.set_status("BongKob is open. When your file is ready, click File and "
                        "choose Send normally.")
        # If BongKob stops in the first seconds, something is wrong (for example a missing library)
        self.window.after(2500, self.check_bongkob_started)

    def check_bongkob_started(self):
        process = self.bongkob_process
        if process is None or process.poll() is None or process.returncode == 0:
            return

        self.bongkob_log.seek(0)
        lines = self.bongkob_log.read().decode("utf-8", errors="replace").strip().splitlines()
        reason = "unknown error"
        if len(lines) > 0:
            reason = lines[-1]
        messagebox.showwarning("SecureChat",
                               "BongKob could not start:\n" + reason + "\n\n"
                               "Its libraries may be missing. Run:\n"
                               "python -m pip install -r " + BONGKOB_FOLDER + "/requirements.txt")
        self.set_status("BongKob could not start.")

    def send_file(self):
        if not self.check_peer_ready():
            return

        # "All files" is first, so every kind of file is shown (also Obscura output)
        path = filedialog.askopenfilename(
            title="Choose a file",
            filetypes=[("All files", "*.*"), ("Images", "*.png *.gif *.jpg *.jpeg")])
        if path == "":
            return
        if os.path.getsize(path) > MAX_FILE_SIZE:
            messagebox.showwarning("SecureChat", "File is too big (max 5 MB).")
            return

        # Read the file as bytes and send it exactly as it is.
        # A PNG with hidden data (LSB) stays safe because nothing is compressed.
        with open(path, "rb") as f:
            file_bytes = f.read()

        # Do not send yet. The user clicks Send.
        self.set_pending(self.current_peer, file_bytes, os.path.basename(path), path)

    # ---------------- Voice message ----------------

    def toggle_voice(self):
        # First click starts recording, second click stops and sends
        if self.recording:
            self.stop_recording(send=True)
        else:
            self.start_recording()

    def start_recording(self):
        if not self.check_peer_ready():
            return
        if sounddevice is None:
            messagebox.showinfo("SecureChat",
                                "Voice needs the sounddevice library.\n"
                                "Run:  python -m pip install sounddevice")
            return

        try:
            self.voice_stream = sounddevice.RawInputStream(
                samplerate=VOICE_RATE, channels=1, dtype="int16", callback=self.on_audio)
            self.voice_stream.start()
        except Exception as error:
            self.voice_stream = None
            messagebox.showwarning("SecureChat", "Cannot use the microphone:\n" + str(error))
            return

        self.voice_chunks = []
        self.voice_peer = self.current_peer
        self.voice_start = time.time()
        self.recording = True
        self.voice_button.configure(text="Stop", fg_color="#d33b3b", text_color="white",
                                    hover_color="#b82f2f")
        self.update_recording_time()

    def on_audio(self, indata, frames, time_info, status):
        # Called by the sound library many times a second. Keep the bytes.
        self.voice_chunks.append(bytes(indata))

    def update_recording_time(self):
        if not self.recording:
            return
        seconds = int(time.time() - self.voice_start)
        self.set_status("Recording... " + str(seconds // 60) + ":" + str(seconds % 60).zfill(2)
                        + "  (click Stop to send)")
        if seconds >= MAX_VOICE_SECONDS:
            self.stop_recording(send=True)
            return
        self.voice_timer = self.window.after(500, self.update_recording_time)

    def stop_recording(self, send):
        self.recording = False
        if self.voice_timer is not None:
            self.window.after_cancel(self.voice_timer)
            self.voice_timer = None
        if self.voice_stream is not None:
            try:
                self.voice_stream.stop()
                self.voice_stream.close()
            except Exception:
                pass
            self.voice_stream = None
        self.voice_button.configure(text="Voice", fg_color="transparent",
                                    text_color=SELECTED_COLOR, hover_color="#e8f1fb")

        if not send:
            return
        sound = b"".join(self.voice_chunks)
        if len(sound) < VOICE_RATE * 2 // 2:   # shorter than half a second
            self.set_status("Recording was too short.")
            return
        if self.voice_peer not in self.peers:
            messagebox.showinfo("SecureChat", self.voice_peer + " is offline.")
            return

        # Put the sound in a .wav file (in memory)
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)          # 16 bit
            w.setframerate(VOICE_RATE)
            w.writeframes(sound)
        wav_bytes = buffer.getvalue()

        # Keep my own copy so I can play it too
        filename = "voice_" + time.strftime("%H%M%S") + ".wav"
        os.makedirs(RECEIVED_FOLDER, exist_ok=True)
        my_path = os.path.join(RECEIVED_FOLDER, "me_" + filename)
        with open(my_path, "wb") as f:
            f.write(wav_bytes)

        # Do not send yet. The user clicks Send.
        self.set_pending(self.voice_peer, wav_bytes, filename, my_path)

    # ---------------- Waiting file (not sent yet) ----------------

    def set_pending(self, peer, data, filename, path):
        self.stop_voice()
        self.pending = {"peer": peer, "bytes": data, "filename": filename, "path": path,
                        "label": file_description(filename, path)}
        self.update_pending_bar()
        self.set_status("Ready. Click Send to send it.")

    def clear_pending(self):
        self.pending = None
        self.update_pending_bar()

    def send_pending(self):
        item = self.pending
        self.pending = None
        self.update_pending_bar()
        self.send_file_bytes(item["peer"], item["bytes"], item["filename"], item["path"])

    def update_pending_bar(self):
        for child in self.pending_bar.winfo_children():
            child.destroy()

        # Only show it in the chat of the person it is for
        if self.pending is None or self.pending["peer"] != self.current_peer:
            self.pending_bar.grid_remove()
            return
        self.pending_bar.grid()

        ctk.CTkButton(self.pending_bar, text="Remove", width=70, height=28,
                      fg_color="transparent", text_color="#d33b3b", hover_color="#fbe9e9",
                      command=self.clear_pending).pack(side="right", padx=10)

        if self.pending["path"].lower().endswith(".wav"):
            play = ctk.CTkButton(self.pending_bar, text="Play", width=60, height=28)
            play.configure(command=lambda b=play: self.play_voice(self.pending["path"], b))
            play.pack(side="left", padx=(10, 0))

        label = self.pending["label"]
        if len(label) > 50:
            label = label[:50] + "..."
        ctk.CTkLabel(self.pending_bar, text="Ready to send:  " + label, text_color="#33402b",
                     anchor="w").pack(side="left", padx=10)

    # Play voice

    def play_voice(self, path, button):
        if winsound is None:
            self.set_status("Playing sound works on Windows. File saved in: " + path)
            return

        # Second click on the same button stops the sound
        if self.playing_path == path:
            self.stop_voice()
            return

        self.stop_voice()
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        self.playing_path = path
        self.playing_button = button
        button.configure(text="Stop")

        # When the sound ends by itself, the button goes back to "Play"
        seconds = 1
        try:
            with wave.open(path, "rb") as w:
                seconds = w.getnframes() / w.getframerate()
        except (wave.Error, OSError, EOFError):
            pass
        self.play_timer = self.window.after(int(seconds * 1000) + 300, self.stop_voice)

    def stop_voice(self):
        if self.play_timer is not None:
            self.window.after_cancel(self.play_timer)
            self.play_timer = None
        if winsound is not None and self.playing_path is not None:
            winsound.PlaySound(None, winsound.SND_PURGE)
        if self.playing_button is not None:
            try:
                self.playing_button.configure(text="Play")
            except tk.TclError:
                pass   # the button is gone because the chat was drawn again
        self.playing_path = None
        self.playing_button = None

    def check_peer_ready(self):
        # Make sure we are chatting with someone who is online
        if self.current_peer is None:
            messagebox.showinfo("SecureChat", "Click a person in the list first.")
            return False
        if self.current_peer not in self.peers:
            messagebox.showinfo("SecureChat", self.current_peer + " is offline.")
            return False
        return True

    # Chat list

    def last_preview(self, name):
        # Text of the last real message, shown under the name
        log = self.chat_logs.get(name, [])
        for message in reversed(log):
            if message["kind"] == "me":
                return "You: " + message["text"]
            if message["kind"] == "them":
                return message["text"]
        return "No messages yet"

    def refresh_contacts(self):
        # Rebuild the list: everyone online, plus anyone we already chatted with
        for child in self.contact_list.winfo_children():
            child.destroy()

        names = set(self.peers.keys()) | set(self.chat_logs.keys())
        for name in sorted(names):
            self.draw_contact(name)

        if len(names) == 0:
            ctk.CTkLabel(self.contact_list, text="Nobody is online yet.\nWaiting for friends...",
                         text_color="#707579").pack(pady=40)

    def draw_contact(self, name):
        is_selected = (name == self.current_peer)

        if is_selected:
            row_color = SELECTED_COLOR
            name_color = "#ffffff"
            small_color = "#dbe9fb"
        else:
            row_color = SIDEBAR_COLOR
            name_color = "#1c1c1c"
            small_color = "#707579"

        row = ctk.CTkFrame(self.contact_list, fg_color=row_color, corner_radius=10, height=64)
        row.pack(fill="x", padx=6, pady=1)
        row.pack_propagate(False)

        avatar = make_avatar(row, name, 46)
        avatar.pack(side="left", padx=(10, 10), pady=9)

        count = self.unread.get(name, 0)
        badge = None
        if count > 0:
            badge = ctk.CTkLabel(row, text=str(count), width=24, height=24, corner_radius=12,
                                 fg_color=SELECTED_COLOR, text_color="white",
                                 font=ctk.CTkFont(size=11, weight="bold"))
            badge.pack(side="right", padx=10)

        text_box = ctk.CTkFrame(row, fg_color="transparent")
        text_box.pack(side="left", fill="x", expand=True)

        status_text = ""
        if name not in self.peers:
            status_text = "  (offline)"
        name_label = ctk.CTkLabel(text_box, text=name + status_text, text_color=name_color, anchor="w",
                                  font=ctk.CTkFont(size=14, weight="bold"), width=0)
        name_label.pack(anchor="w", pady=(10, 0))

        preview = self.last_preview(name)
        if len(preview) > 26:
            preview = preview[:26] + "..."
        preview_label = ctk.CTkLabel(text_box, text=preview, text_color=small_color, anchor="w",
                                     font=ctk.CTkFont(size=12), width=0)
        preview_label.pack(anchor="w")

        # Clicking anywhere on the row opens the chat
        clickable = [row, avatar, avatar.letter_label, text_box, name_label, preview_label]
        if badge is not None:
            clickable.append(badge)
        for widget in clickable:
            widget.bind("<Button-1>", lambda event, who=name: self.select_peer(who))

    def select_peer(self, name):
        # A waiting file belongs to one chat, so remove it if the chat changes
        if self.pending is not None and self.pending["peer"] != name:
            self.clear_pending()
            self.set_status("The waiting file was removed because you changed chat.")
        self.stop_voice()
        self.current_peer = name
        self.unread[name] = 0
        self.update_header()
        self.show_chat()
        self.refresh_contacts()
        self.update_pending_bar()
        self.message_entry.focus()

    # Chat area

    def update_header(self):
        for child in self.header_left.winfo_children():
            child.destroy()

        if self.current_peer is None:
            ctk.CTkLabel(self.header_left, text="Select a chat",
                         font=ctk.CTkFont(size=15, weight="bold"), text_color="#1c1c1c").pack()
            return

        make_avatar(self.header_left, self.current_peer, 38).pack(side="left")
        info = ctk.CTkFrame(self.header_left, fg_color="transparent")
        info.pack(side="left", padx=10)
        ctk.CTkLabel(info, text=self.current_peer, font=ctk.CTkFont(size=15, weight="bold"),
                     text_color="#1c1c1c", anchor="w", width=0).pack(anchor="w")

        if self.current_peer in self.peers:
            status_text = "online - end-to-end encrypted"
            status_color = "#2e9e4a"
        else:
            status_text = "offline"
            status_color = "#8a8f93"
        ctk.CTkLabel(info, text=status_text, font=ctk.CTkFont(size=12),
                     text_color=status_color, anchor="w", width=0).pack(anchor="w")

    def show_chat(self):
        # Draw all saved messages of the open chat
        for child in self.message_area.winfo_children():
            child.destroy()

        if self.current_peer is None:
            ctk.CTkLabel(self.message_area, text="  Select a chat to start messaging  ",
                         fg_color="#8fae7e", text_color="white", corner_radius=12,
                         height=26).pack(pady=40)
            return

        for message in self.chat_logs.get(self.current_peer, []):
            self.draw_message(message)
        self.scroll_to_bottom()

    def add_message(self, name, kind, text, side="them", path=None):
        # Save the message, and draw it if this chat is open
        message = {"kind": kind, "text": text, "time": time.strftime("%H:%M"), "path": path, "side": side}
        if name not in self.chat_logs:
            self.chat_logs[name] = []
        self.chat_logs[name].append(message)

        if name == self.current_peer:
            self.draw_message(message)
            self.scroll_to_bottom()
        else:
            if kind == "them":
                self.unread[name] = self.unread.get(name, 0) + 1

        self.refresh_contacts()

    def draw_message(self, message):
        kind = message["kind"]

        if kind == "system":
            ctk.CTkLabel(self.message_area, text="  " + message["text"] + "  ",
                         fg_color="#8fae7e", text_color="white", corner_radius=10,
                         height=22, font=ctk.CTkFont(size=11)).pack(pady=6)
            return

        # A normal message bubble
        if kind == "me":
            bubble_color = MY_BUBBLE
            where = "e"
            time_color = "#5a9a4a"
        else:
            bubble_color = THEIR_BUBBLE
            where = "w"
            time_color = "#9aa0a6"

        row = ctk.CTkFrame(self.message_area, fg_color="transparent")
        row.pack(fill="x", pady=2)
        bubble = ctk.CTkFrame(row, fg_color=bubble_color, corner_radius=14)
        bubble.pack(anchor=where, padx=10)

        # A voice message gets a Play button
        if message["path"] is not None and message["path"].lower().endswith(".wav"):
            play = ctk.CTkButton(bubble, text="Play", width=60, height=28)
            play.configure(command=lambda p=message["path"], b=play: self.play_voice(p, b))
            play.pack(padx=12, pady=(8, 0), anchor="w")

        # Show a small picture if this is a PNG or GIF file
        if message["path"] is not None:
            photo = self.load_thumbnail(message["path"])
            if photo is not None:
                picture = tk.Label(bubble, image=photo, bd=0, bg=bubble_color, cursor="hand2")
                picture.pack(padx=8, pady=(8, 0))
                picture.bind("<Button-1>", lambda event, p=message["path"]: self.open_file(p))
            elif not message["path"].lower().endswith(".wav"):
                # Any other file gets an Open button
                open_button = ctk.CTkButton(bubble, text="Open", width=60, height=28)
                open_button.configure(command=lambda p=message["path"]: self.open_file(p))
                open_button.pack(padx=12, pady=(8, 0), anchor="w")

        ctk.CTkLabel(bubble, text=message["text"], text_color="#111111", wraplength=420,
                     justify="left", anchor="w", width=0,
                     font=ctk.CTkFont(size=14)).pack(padx=12, pady=(7, 0), anchor="w")
        ctk.CTkLabel(bubble, text=message["time"], text_color=time_color, width=0,
                     font=ctk.CTkFont(size=10)).pack(padx=10, pady=(0, 4), anchor="e")

    def load_thumbnail(self, path):
        # Only PNG and GIF can be shown. Other files are just saved.
        lower_path = path.lower()
        if not (lower_path.endswith(".png") or lower_path.endswith(".gif")):
            return None
        try:
            photo = tk.PhotoImage(master=self.window, file=path)
        except tk.TclError:
            return None

        factor = 1
        while photo.width() // factor > 280 or photo.height() // factor > 220:
            factor = factor + 1
        if factor > 1:
            photo = photo.subsample(factor, factor)

        self.photo_refs.append(photo)
        return photo

    def open_file(self, path):
        # Some file types can run a program, so ask first
        if path.lower().endswith(RISKY_FILES):
            answer = messagebox.askyesno("SecureChat",
                                         "This kind of file can run a program on your computer.\n"
                                         "Open it only if you trust the sender.\n\n"
                                         "Open it anyway?", default="no")
            if not answer:
                return
        if hasattr(os, "startfile"):
            os.startfile(path)
        else:
            self.set_status("Opening files works on Windows. File saved in: " + path)

    def scroll_to_bottom(self):
        self.window.after(60, self.scroll_now)

    def scroll_now(self):
        self.window.update_idletasks()
        self.message_area._parent_canvas.yview_moveto(1.0)

    def set_status(self, text):
        self.status_label.configure(text=text)

    def on_close(self):
        if self.recording:
            self.stop_recording(send=False)
        self.stop_voice()
        if self.after_id is not None:
            self.window.after_cancel(self.after_id)
        if self.sock is not None:
            # shutdown tells the server that we left
            try:
                self.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.sock.close()
            except OSError:
                pass
        self.window.destroy()


def main():
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    window = ctk.CTk()
    ModernChatApp(window)
    window.mainloop()


if __name__ == "__main__":
    main()