"""Desktop pull button. Run beside the configured helper."""
import subprocess
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk

root = tk.Tk()
root.title("BlueDentist")
frame = ttk.Frame(root, padding=20)
frame.pack(fill="both", expand=True)
status = tk.StringVar(value="Soundcore Q20i")
result = []


def collect():
    if not result:
        root.after(100, collect)
        return
    status.set(result.pop())
    button.state(["!disabled"])


def request():
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.append(str(Path(__file__).with_name("helper.py")))
    command.append("pull")
    try:
        response = subprocess.run(command, capture_output=True, text=True, timeout=95)
        result.append("Q20i output confirmed." if response.returncode == 0 else
                      (response.stderr.strip().splitlines() or ["Pull failed"])[-1])
    except OSError as error:
        result.append(str(error))
    except subprocess.TimeoutExpired:
        result.append("Timed out waiting for the desktop helper.")


def pull():
    button.state(["disabled"])
    status.set("Requesting headset…")
    threading.Thread(target=request, daemon=True).start()
    root.after(100, collect)


button = ttk.Button(frame, text="Pull Q20i to this computer", command=pull)
button.pack(pady=8)
ttk.Label(frame, textvariable=status, wraplength=340).pack()
root.mainloop()

