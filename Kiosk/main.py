import cv2
import queue
import time
import threading

import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk

from recognizer import Recognizer
from detect_face import DetectFace
from camera import Camera
from attendance_log import AttendanceLog
from facedb import FaceDB
from db_sync import sync_csv


# ---------------------------------------------- Instances -----------------------------------------------------

db=FaceDB("./data/embeddings.npz")
recognizer=Recognizer(db, threshold=0.45, margin=0.05, confirm=3, cooldown=10.0)
log=AttendanceLog("./data/attendance.csv")

cam=Camera(1)
detector=DetectFace(db, recognizer, log.is_marked)

frames = cam.frames()
sync_q=queue.Queue()

# --------------------------------------------- Functions --------------------------------------------------------

def mode_change():
    detector.set_mode(mode_var.get())

def run_sync():
    sync_btn.state(["disabled"]);
    status_var.set("Syncing...");

    def work():
        try:
            sync_q.put(("ok", sync_csv()))
        except Exception as e:
            sync_q.put(("err", e))
    threading.Thread(target=work, daemon=True).start()

def process_sync():
    try:
        kind, payload=sync_q.get_nowait()
    except queue.Empty:
        return
    sync_btn.state(["!disabled"])
    if kind == "ok":
        status_var.set(f"Sync done: {payload['inserted']} new, "
            f"{payload['already_present']} already there, "
            f"{payload['invalid']} invalid.")
    else:
        status_var.set(f"Sync failed: {payload}")

def start_enroll():
    sid=sid_var.get().strip()
    name=name_var.get().strip()
    dept=dept_var.get().strip()
    if not (sid and name and dept):
        messagebox.showwarning("Enroll", "Enter a student ID, name & department first.")
        return
    detector.start_enrollment(student_id=sid, name=name, department=dept, needed=12)
    status_var.set(f"Enrolling {sid}... look at the camera")

def show(frame):
    rgb=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    photo=ImageTk.PhotoImage(Image.fromarray(rgb))
    video_label.configure(image=photo)
    video_label.image=photo

def tick():
    root.after(15, tick)
    frame=next(frames)
    frame=detector.detect(frame)
    process_event()
    process_sync()
    show(frame)
    
def on_close():
    detector.stop()
    cam.release()
    root.destroy()

def process_event():
    while True:
        try:
            event = detector.events.get_nowait()
        except queue.Empty:
            break
        if event[0] == "match":
            sid = event[1]
            meta=db.get_meta(sid)
            who=meta["name"] or event[1]
            status_var.set(f"Marked present: {who}" if log.mark(sid, meta["name"], meta["department"]) 
                else f"{who}: Already marked today!")
        elif event[0]=="already":
            meta=db.get_meta(event[1])
            status_var.set(f"{meta['name'] or event[1]}: Already marked today!")
        elif event[0]== "spoof":
            status_var.set(f"Liveness failed for {event[1]} ({event[2]})")
        elif event[0]=="enrolled":
            who=event[4] or event[1]
            status_var.set(f"Enrolled {who}: {event[2]} samples")
            sid_var.set("")
            name_var.set("")
            dept_var.set("")
        elif event[0]== "enroll samples":
            status_var.set(f"Enrolling {event[4]} ({event[1]}): {event[2]}/{event[3]}")
            
# ---------------------------------------------- UI section -----------------------------------------------------
root=tk.Tk()
root.title("kiosk")

mode_var=tk.StringVar(value="detect")
status_var=tk.StringVar(value="Ready")
status_label=ttk.Label(root, textvariable=status_var)
sid_var=tk.StringVar()
name_var=tk.StringVar()
dept_var=tk.StringVar()

video_label = ttk.Label(root)
video_label.pack()
frm=ttk.Frame(root, padding=10)
frm.pack()
status_label.pack()
# Student ID
ttk.Label(frm, text="Student ID").pack(anchor="w")
ttk.Entry(frm, textvariable=sid_var).pack(fill="x")
# Student name
ttk.Label(frm, text="Student Name").pack(anchor="w")
ttk.Entry(frm, textvariable=name_var).pack(fill="x")
# Department Name
ttk.Label(frm, text="Department").pack(anchor="w")
ttk.Combobox(frm, textvariable=dept_var, state="readonly", values=["MCA", "IT", "CSE", "BCA", "ECE", "AIML", "CSDS", "CE"]).pack(fill="x")

# Enrollment button
ttk.Button(frm, text="Enroll", command=start_enroll).pack(fill="x")
# Sync Button
sync_btn=ttk.Button(frm, text="Sync Data", command=run_sync)
sync_btn.pack(fill="x")
# Video mode
ttk.Radiobutton(frm, text="Attendance", value="recognize", variable=mode_var, command=mode_change).pack(anchor="w")
ttk.Radiobutton(frm, text="Preview", value="detect", variable=mode_var, command=mode_change).pack(anchor="w")
# --------------------------- Entry & Exit Point ------------------------------
root.protocol("WM_DELETE_WINDOW", on_close)
tick()
root.mainloop()