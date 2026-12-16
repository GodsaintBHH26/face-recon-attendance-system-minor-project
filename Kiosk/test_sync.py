import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk

from db_sync import sync_csv

sync_q=queue.Queue()
def run_sync():
    sync_btn.state(["disabled"]);
    status_var.set("Syncing...");

    def work():
        try:
            sync_q.put(("ok", sync_csv()))
        except Exception as e:
            sync_q.put(("err", e))
    threading.Thread(target=work, daemon=True).start()
    root.after(100, process_sync)

def process_sync():
    try:
        kind, payload=sync_q.get_nowait()
    except queue.Empty:
        root.after(100, process_sync)
        return
    sync_btn.state(["!disabled"])
    if kind == "ok":
        status_var.set(f"Sync done: {payload['inserted']} new, "
            f"{payload['already_present']} already there, "
            f"{payload['invalid']} invalid.")
    else:
        status_var.set(f"Sync failed: {payload}")


root=tk.Tk()
root.title("Testing Sync")
status_var=tk.StringVar(value="Ready")
status_label=ttk.Label(root, textvariable=status_var).pack()
frm=ttk.Frame(root, padding=10)
frm.pack()

sync_btn=ttk.Button(frm, text="sync", command=run_sync)
sync_btn.pack(fill="x")
root.mainloop()
