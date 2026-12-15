import argparse
import os
import queue
import time
import threading

import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk

from attendance_log import AttendanceLog
from facedb import FaceDB
from recognizer import Recognizer
from db_sync import sync_csv


# ---------------------------------------------- Instances -----------------------------------------------------

db=FaceDB("./data/embeddings.npz")
recognizer=Recognizer(db, threshold=0.45, margin=0.05, confirm=3, cooldown=10.0)
log=AttendanceLog("./data/attendance.csv")

cam=Camera(1)
detector=DetectFace(db, recognizer)

frames = cam.frames()
sync_q=queue.Queue()

# --------------------------------------------- Functions --------------------------------------------------------

def mode_change():
    detector.set_mode(mode_var.get())

def run_sync():
    pass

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
ttk.Combobox(frm, textvariable=dept_var, values=["MCA", "IT", "CSE", "BCA", "ECE", "AIML", "CSDS", "CE"]).pack(fill="x")

# Enrollment button
ttk.Button(frm, text="Enroll", command=start_enroll).pack(fill="x")
# Sync Button
sync_btn=ttk.Button(frm, text="Sync Data", command=run_sync)
sync_btn.pack(fill="x")
# Video mode
ttk.Radiobutton(frm, text="Attendence", value="recognize", variable=mode_var, command=mode_change).pack(anchor="w")
ttk.Radiobutton(frm, text="Preview", value="detect", variable=mode_var, command=mode_change).pack(anchor="w")
# --------------------------- Entry & Exit Point ------------------------------
root.protocol("WM_DELETE_WINDOW", on_close)
tick()
root.mainloop()
=======
from camera import Camera
from db import get_connection
from detect_face import DetectFace
from facedb import FaceDB
from recognizer import Recognizer


def parse_args():
    parser = argparse.ArgumentParser(description="Face Recognition Attendance Kiosk")
    parser.add_argument("--mode", choices=["recognize", "detect"], default="recognize")
    parser.add_argument("--enroll", type=str, default=None, help="Student ID to enroll immediately")
    parser.add_argument("--samples", type=int, default=12, help="Number of face samples for enrollment")
    parser.add_argument("--camera", type=int, default=None, help="Camera device index")
    parser.add_argument("--auto-close-on-enroll", action="store_true", help="Exit shortly after enrollment completes")
    return parser.parse_args()


def main():
    args = parse_args()

    threshold = float(os.environ.get("FACE_SIMILARITY_THRESHOLD", "0.45"))
    db = FaceDB()
    recognizer = Recognizer(db, threshold=threshold, margin=0.05, confirm=3, cooldown=10.0)
    log = AttendanceLog()

    # Probe DB status once for HUD
    conn = get_connection()
    db_label = "PostgreSQL + Local" if conn is not None else "Local Cache"
    if conn is not None:
        conn.close()

    cam = Camera(args.camera)
    detector = DetectFace(db, recognizer)
    detector.set_mode(args.mode)

    if args.enroll:
        detector.start_enrollment(args.enroll, needed=args.samples)

    status, status_until = "", 0.0
    enroll_done_at = None

    def show_status(text, seconds=3.0):
        nonlocal status, status_until
        status, status_until = text, time.time() + seconds

    try:
        for frame in cam.frames():
            face = detector.detect(frame)
            while True:
                try:
                    event = detector.events.get_nowait()
                except queue.Empty:
                    break
                if event[0] == "match":
                    sid = event[1]
                    show_status(
                        f"Marked present: {sid}"
                        if log.mark(sid, source="kiosk")
                        else f"{sid}: Already marked today!"
                    )
                elif event[0] == "enrolled":
                    show_status(f"Enrolled {event[1]} ({event[2]} samples)")
                    if args.auto_close_on_enroll:
                        enroll_done_at = time.time() + 1.5

            if time.time() < status_until:
                cv2.putText(face, status, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

            hud = f"Mode: {detector.mode.upper()} | DB: {db_label} | [R]ecognize [D]etect [E]nroll [Q]uit"
            cv2.putText(face, hud, (10, face.shape[0] - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)

            cv2.imshow("Kiosk", face)
            if enroll_done_at is not None and time.time() >= enroll_done_at:
                break

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            elif key == ord("r"):
                detector.set_mode("recognize")
                show_status("Switched to RECOGNIZE mode", 2.0)
            elif key == ord("d"):
                detector.set_mode("detect")
                show_status("Switched to DETECT mode", 2.0)
            elif key == ord("e"):
                sid = input("Student ID to enroll: ").strip()
                if sid:
                    detector.start_enrollment(sid, needed=args.samples)
                    show_status(f"Enrolling {sid}...", 2.0)
    finally:
        detector.stop()
        cam.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
>>>>>>> b35e8f99b4b7b685f6d0fb39c1c07d65c61ecd9b
