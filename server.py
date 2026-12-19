# server.py
# The server only passes messages between users.
# It never has any private key, so it cannot read the messages.

import socket
import threading
import json

HOST = "0.0.0.0"
PORT = 5000

SHOW_DEBUG = True

users = {}
lock = threading.Lock()

def send_json(conn, data):
    line = json.dumps(data) + "\n"
    conn.sendall(line.encode("utf-8"))


def send_to_user(name, data):
    # Send a message to one user (if they are online)
    with lock:
        user = users.get(name)
        if user is None:
            return False
        try:
            send_json(user["conn"], data)
        except OSError:
            return False
    return True


def tell_everyone_except(skip_name, data):
    with lock:
        for name in users:
            if name == skip_name:
                continue
            try:
                send_json(users[name]["conn"], data)
            except OSError:
                pass


def show_what_server_sees(message):
    # Print everything the server can see about a message
    print("")
    print("======== WHAT THE SERVER SEES ========")
    print("type     :", message.get("type"))
    print("from     :", message.get("from"))
    print("to       :", message.get("to"))
    if message.get("filename") is not None:
        print("filename :", message.get("filename"), "(not hidden)")
    print("nonce    :", message.get("nonce"))
    data_text = message.get("data", "")
    print("data     :", data_text[:70] + "...  (" + str(len(data_text)) + " characters)")
    print("=> This is locked data. The server has no key, so it cannot read the message.")
    print("======================================")


def handle_client(conn, address):
    name = None
    reader = conn.makefile("r", encoding="utf-8")

    try:
        for line in reader:
            try:
                message = json.loads(line)
            except ValueError:
                continue

            message_type = message.get("type")

            if message_type == "join":
                new_name = message.get("name", "").strip()
                pubkey = message.get("pubkey", "")

                if new_name == "" or pubkey == "":
                    send_json(conn, {"type": "error", "text": "Name and key are needed."})
                    break

                with lock:
                    name_taken = new_name in users
                    if not name_taken:
                        # Make a list of people already online
                        online = []
                        for other_name in users:
                            online.append({"name": other_name, "pubkey": users[other_name]["pubkey"]})
                        users[new_name] = {"conn": conn, "pubkey": pubkey}

                if name_taken:
                    send_json(conn, {"type": "error", "text": "That name is already used."})
                    break

                name = new_name
                print(name, "joined from", address)
                send_json(conn, {"type": "users", "users": online})
                tell_everyone_except(name, {"type": "user_joined", "name": name, "pubkey": pubkey})

            elif message_type == "msg" or message_type == "image":
                if name is None:
                    continue
                target = message.get("to", "")
                # The server writes the real sender's name, so nobody can fake it
                message["from"] = name
                if SHOW_DEBUG:
                    show_what_server_sees(message)
                sent = send_to_user(target, message)
                if not sent:
                    send_json(conn, {"type": "error", "text": target + " is not online."})

    except OSError:
        pass
    finally:
        if name is not None:
            with lock:
                if name in users:
                    del users[name]
            print(name, "left")
            tell_everyone_except(name, {"type": "user_left", "name": name})
        conn.close()


def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen()
    print("SecureChat server running on port", PORT)

    while True:
        conn, address = server.accept()
        thread = threading.Thread(target=handle_client, args=(conn, address), daemon=True)
        thread.start()


if __name__ == "__main__":
    main()