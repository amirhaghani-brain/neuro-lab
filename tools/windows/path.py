"""Gives the terminal of this person the word lab, or takes it away: path.py add FOLDER, path.py remove FOLDER."""

import ctypes
import sys
import winreg

what, folder = sys.argv[1:]
with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
    try:
        text, kind = winreg.QueryValueEx(key, "Path")
    except FileNotFoundError:
        text, kind = "", winreg.REG_EXPAND_SZ
    if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
        sys.exit("The setting Path is not a text. It stays as it is.")
    there = folder.lower() in (p.strip().rstrip("\\").lower() for p in text.split(";"))
    if what == "add" and not there:              # at the end, so that a command lab of somebody else stays the first
        winreg.SetValueEx(key, "Path", 0, kind, ";".join(filter(None, [text.rstrip(";"), folder])))
    elif what == "remove" and there:
        winreg.SetValueEx(key, "Path", 0, kind, ";".join(p for p in text.split(";") if p.strip().rstrip("\\").lower() != folder.lower()))
ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "Environment", 2, 2000, None)       # new terminals see it at once
