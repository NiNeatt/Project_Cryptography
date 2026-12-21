# SecureChat
    SecureChat is a desktop chat app with end-to-end encryption (E2EE). It is written in Python.

    When user send a message, file, or voice message, SecureChat app encrypts it. Only the person receiving it can decrypt and read it. The server only sends the encrypted data and cannot read it.

    It also includes an integration with BongKob, an image protection tool developed by my teammate. BongKob provides features such as image encryption, hiding secret messages inside images, and checking images. Users can open BongKob directly from SecureChat and use it to protect their images before sending them through the chat. 

I. Main Features
    _ End-to-End Encryption (E2EE): Protects text messages, files, images, and voice messages. Data is encrypted on the sender's computer and can only be decrypted by the intended receiver.

    _ Multiple users can connect to the server at the same time. Each conversation is between two users.

    _ Send and receive text messages.

    _ Send files and images up to 5 MB. 

    _ Send voice messages by recording and clicking Send. The receiver can play and stop the voice message.

    _ Open BongKob directly from the chat window by selecting File → Use BongKob tool.

II. How End-to-End Encryption Works
    SecureChat uses several cryptographic methods to protect messages and files.

    1. Key generation (X25519): When the application starts, it creates a public key and a private key. The private key stays in the computer's memory and is never sent to the server. The public key is shared with the server.

    2. Shared secret: When two users start chatting, their private key and the other user's public key are used to create the same shared secret.

    3. Key derivation (HKDF-SHA256): The shared secret is used to generate a 32-byte AES key. Each pair of users has its own shared key.

    4. Encryption (AES-256-GCM): Messages, files, and voice messages are encrypted before being sent. A new random 12-byte nonce is used for each encryption.

    5. Server relay: The server receives the encrypted data and forwards it to the intended receiver. Since the server does not have the encryption key, it cannot read the original content.

    6. Decryption: The receiver uses the same shared key to decrypt the received data. AES-GCM also checks whether the encrypted data has been changed. If the data has been modified, decryption fails.

III. Project Structure

    The main files and folders used in SecureChat are:

        File / Folder : Description

        _ securechat_crypto.py: Contains the encryption and decryption functions, including key generation, shared key creation, and AES-GCM operations.

        _ server.py: Runs the relay server, manages online users, and forwards encrypted messages and files.

        _ chat.py: Contains the desktop chat interface and handles user interactions.

        _ requirements.txt: Contains the Python libraries required to run SecureChat.

        _ received/: Stores files and voice messages received from other users. This folder is created by the application.

        _ BongKob/: Contains BongKob tool

            
        │   .gitignore
        │   chat.py
        │   README.md
        │   requirements.txt
        │   securechat_crypto.py
        │   server.py
        │   
        ├───BongKob
        │   │   .gitignore
        │   │   analysis_report.py
        │   │   app.py
        │   │   build_exe.bat
        │   │   cli.py
        │   │   README.md
        │   │   requirements-build.txt
        │   │   requirements.txt
        │   │
        │   ├───bongkob
        │   │   │   analysis.py
        │   │   │   crypto.py
        │   │   │   detect.py
        │   │   │   imgcrypt.py
        │   │   │   secure.py
        │   │   │   share.py
        │   │   │   stego.py
        │   │   │   __init__.py
        │   │   │
        │   │   └───__pycache__
        │   │           analysis.cpython-311.pyc
        │   │           crypto.cpython-311.pyc
        │   │           detect.cpython-311.pyc
        │   │           imgcrypt.cpython-311.pyc
        │   │           secure.cpython-311.pyc
        │   │           share.cpython-311.pyc
        │   │           stego.cpython-311.pyc
        │   │           __init__.cpython-311.pyc
        │   │
        │   └───Tests
        │           test_analysis.py
        │           test_crypto.py
        │           test_detect.py
        │           test_imgcrypt.py
        │           test_share.py
        │           test_stego.py
        │           __init__.py
        │
        ├───received
        │       Seyha_Screenshot 2026-12-08 133347.png
        │
        └───__pycache__
                securechat_crypto.cpython-311.pyc
IV. Requirements
    Before running the project, make sure the computer has:
        Windows operating system.
        Python 3.11 installed.
        A microphone if user want to send voice messages.
        An internet or local network connection if users connect from different computers.

    The project uses the following Python libraries:

    Library: 
    _ cryptography: Provides X25519, HKDF, and AES-GCM for encryption.
    _ customtkinter: Used to create the desktop chat interface.
    _ sounddevice: Used to record voice messages.

V.  Installation Steps
    1. Install Python: Download and install Python 3.11
    2. Clone the Project: git clone --branch SecureChat --single-branch https://github.com/NiNeatt/Project_Cryptography.git

    3. Open the Project Folder: Go to the dorectiry that contains
        _ chat.py
        _ server.py
        _ securechat_crypto.py
        
    4. Install Required Libraries
        Run this command in the terminal:
        python -m pip install -r requirements.txt

VI. Running SecureChat
    1. Start Server: run python server.py in ternimal
    2. Start the First User: Open another terminal in the same project folder and run:
        python chat.py
        _ login window will appear
        _ Enter a username and leave the server address as 127.0.0.1 if the server is running on the same computer.
        _ Click Connect to enter the chat application.
    3. Start the Second User: Open another terminal and run: 
        python chat.py
        _ Enter a different username and click Connect.
        _After both users connect, their names should appear in the user list on the left side of the chat window.

VII. Connecting Two Computers
    SecureChat can also be tested between two computers connected to the same Wi-Fi or local network.
    Follow these steps:
        _ Connect both computers to the same Wi-Fi or local network.

        _ On the computer that will run the server, open Command Prompt and type:
            ipconfig

            Find the IPv4 Address of that computer. For example:

            192.168.1.10

            Start the server on that computer:

            python server.py

            If Windows Firewall asks for permission, allow Python on private networks.

            On the second computer, download the project, install the required libraries, and run:

            python chat.py

        _ In the login window, enter the IPv4 address of the computer running the server instead of 127.0.0.1.

        _ Enter a username and click Connect.
        _ After connecting, users can start chatting and sending messages, files, and voice messages.

VIII. Using BongKob
    BongKob is an image protection tool developed by my Team Member. 

    SecureChat can open BongKob as a separate application from the chat window. If BongKob is not installed, the main chat application can still work normally.
    Install BongKob: 

    _ Download the BongKob branch into a folder named exactly BongKob

    _ Run: git clone --branch Bongkob --single-branch https://github.com/NiNeatt/Project_Cryptography.git BongKob

    _ Then install its required libraries:

    _ python -m pip install -r BongKob/requirements.txt

    _ Use BongKob with SecureChat

    _ Open SecureChat and select File → Use BongKob tool and The BongKob application will open.

    _ Use BongKob to encrypt an image or hide a secret message inside an image.

    _ Return to the SecureChat window.

    _ Select File → Send normally and choose the file created by BongKob.

    _ Click Send to send the file to the other user.

IX. Limitations

    _ There are some limitations in the current version of SecureChat:

        1. No forward secrecy: The same shared key is used throughout a chat session. If the key is exposed, messages encrypted with that key may also be at risk.

        2. No user accounts: Users only enter a username when connecting. Usernames are not verified, so another person could use the same name after it becomes available.

        3. Server can see connection information: The server can see who is communicating, the time of communication, data size, and file names. However, it cannot read the encrypted message or file contents.
     
        4. No group chat: Each conversation is between two users only.

        5. No offline messages: Both users must be online to communicate.

        6. No saved chat history: Messages are not stored as chat history after the application closes.

        7. Windows limitation: Opening files and playing voice messages are currently supported on Windows only.






