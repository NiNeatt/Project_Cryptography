@echo off
REM Build Bongkob as a Windows program (a folder with Bongkob.exe inside).
REM Run this inside your activated venv:   build_exe.bat
pip install pyinstaller
python -m PyInstaller --noconfirm --windowed --name Bongkob --collect-all customtkinter --collect-all skimage --collect-all tkinterdnd2 app.py
echo.
echo Done. Your program is in:  dist\Bongkob\Bongkob.exe
echo Test it:  dist\Bongkob\Bongkob.exe --selftest   (then open selftest_result.txt)
echo Share it: zip the whole dist\Bongkob folder.
pause
