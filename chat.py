# chat.py
# Install:  pip install customtkinter

import os
import json
import time
import base64
import socket
import threading
import queue
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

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

# Colors
SIDEBAR_COLOR = "#ffffff"
SELECTED_COLOR = "#3390ec"
CHAT_BACKGROUND = "#cfe0bf"
MY_BUBBLE = "#e6f7c9"
THEIR_BUBBLE = "#ffffff"
BAR_COLOR = "#ffffff"
AVATAR_COLORS = ["#e17076", "#7bc862", "#e5ca77", "#65aadd", "#a695e7", "#ee7aae", "#6ec9cb", "#faa774"]


def color_for(name):
    total = 0
    for letter in name:
        total = total + ord(letter)
    return AVATAR_COLORS[total % len(AVATAR_COLORS)]


def make_avatar(parent, name, size):
    # A colored circle with the first letter of the name
    # A frame with the same width and height and round corners is a perfect circle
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

        # Network
        self.sock = None
        self.incoming = queue.Queue()  # the network thread puts messages here
        self.after_id = None

        self.login_frame = None
        self.main_frame = None
        self.build_login_screen()

        self.window.protocol("WM_DELETE_WINDOW", self.on_close)

    # ---------------- Login screen ----------------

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

    # ---------------- Main screen ----------------

    def build_main_screen(self):
        self.main_frame = ctk.CTkFrame(self.window, fg_color="transparent", corner_radius=0)
        self.main_frame.pack(fill="both", expand=True)
        self.main_frame.grid_columnconfigure(1, weight=1)
        self.main_frame.grid_rowconfigure(0, weight=1)

        # ----- Left side: list of chats -----
        sidebar = ctk.CTkFrame(self.main_frame, width=300, corner_radius=0, fg_color=SIDEBAR_COLOR)
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)
        sidebar.pack_propagate(False)

        top = ctk.CTkFrame(sidebar, fg_color="transparent")
        top.pack(fill="x", padx=14, pady=(14, 8))
        make_avatar(top, self.my_name, 40).pack(side="left")
        names = ctk.CTkFrame(top, fg_color="transparent")
        names.pack(side="left", padx=10)
        ctk.CTkLabel(names, text="SecureChat", font=ctk.CTkFont(size=16, weight="bold"),
                     text_color="#1c1c1c", anchor="w").pack(anchor="w")
        ctk.CTkLabel(names, text="You: " + self.my_name, text_color="#707579",
                     font=ctk.CTkFont(size=12), anchor="w").pack(anchor="w")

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

        # Bottom bar
        bar = ctk.CTkFrame(right, height=62, corner_radius=0, fg_color=BAR_COLOR)
        bar.grid(row=2, column=0, sticky="ew")
        ctk.CTkButton(bar, text="Image", width=70, height=38, fg_color="transparent",
                      text_color=SELECTED_COLOR, hover_color="#e8f1fb",
                      command=self.send_image).pack(side="left", padx=(10, 4), pady=12)
        self.message_entry = ctk.CTkEntry(bar, height=38, border_width=0, fg_color="#f1f3f4",
                                          placeholder_text="Write a message...")
        self.message_entry.pack(side="left", fill="x", expand=True, pady=12)
        self.message_entry.bind("<Return>", lambda event: self.send_text())
        ctk.CTkButton(bar, text="Send", width=70, height=38, command=self.send_text).pack(
            side="left", padx=10, pady=12)

        self.status_label = ctk.CTkLabel(right, text="Connected.", text_color="#4a5d3d",
                                         font=ctk.CTkFont(size=11), anchor="w")
        self.status_label.grid(row=3, column=0, sticky="ew", padx=10)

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

    # ---------------- Receiving ----------------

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
            self.add_message(sender, "them", "File: " + safe_name, path=save_path)

    # Sending

    def send_text(self):
        text = self.message_entry.get().strip()
        if text == "":
            return
        if not self.check_peer_ready():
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

    def send_image(self):
        if not self.check_peer_ready():
            return

        path = filedialog.askopenfilename(
            title="Choose an image or file",
            filetypes=[("Images", "*.png *.gif *.jpg *.jpeg"), ("All files", "*.*")])
        if path == "":
            return
        if os.path.getsize(path) > MAX_FILE_SIZE:
            messagebox.showwarning("SecureChat", "File is too big (max 5 MB).")
            return

        # Read the file as bytes and send it exactly as it is.
        # A PNG with hidden data (LSB) stays safe because nothing is compressed.
        with open(path, "rb") as f:
            file_bytes = f.read()

        key = self.get_key_for(self.current_peer)
        extra_info = self.my_name + "->" + self.current_peer
        nonce, locked = encrypt_bytes(key, file_bytes, extra_info)

        self.send_json({
            "type": "image",
            "to": self.current_peer,
            "filename": os.path.basename(path),
            "nonce": base64.b64encode(nonce).decode(),
            "data": base64.b64encode(locked).decode(),
        })
        self.add_message(self.current_peer, "me", "File: " + os.path.basename(path), path=path)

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
        self.current_peer = name
        self.unread[name] = 0
        self.update_header()
        self.show_chat()
        self.refresh_contacts()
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

        # Show a small picture if this is a PNG or GIF file
        if message["path"] is not None:
            photo = self.load_thumbnail(message["path"])
            if photo is not None:
                picture = tk.Label(bubble, image=photo, bd=0, bg=bubble_color, cursor="hand2")
                picture.pack(padx=8, pady=(8, 0))
                picture.bind("<Button-1>", lambda event, p=message["path"]: self.open_file(p))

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
        # Click on a picture to open it 
        if hasattr(os, "startfile"):
            os.startfile(path)

    def scroll_to_bottom(self):
        self.window.after(60, self.scroll_now)

    def scroll_now(self):
        self.window.update_idletasks()
        self.message_area._parent_canvas.yview_moveto(1.0)

    def set_status(self, text):
        self.status_label.configure(text=text)

    def on_close(self):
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