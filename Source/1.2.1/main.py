"""Desktop entry point; no network access or game injection."""
from pathlib import Path
import ctypes
import sys
import tkinter as tk
from tkinter import messagebox


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    from editor_ui import run_app
    initial = next((arg for arg in sys.argv[1:] if arg.lower().endswith('.dat')), None)
    run_app(initial)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # A windowed executable must report startup failures instead of silently exiting.
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror('存档编辑器无法启动', str(error), parent=root)
        root.destroy()
