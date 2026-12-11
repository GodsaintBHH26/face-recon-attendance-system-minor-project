import cv2
import queue
import time

from recognizer import Recognizer
from detect_face import DetectFace
from camera import Camera
from attendance_log import AttendanceLog
from recognizer import Recognizer
from facedb import FaceDB


db=FaceDB("./data/embeddings.npz")
recognizer=Recognizer(db, threshold=0.45, margin=0.05, confirm=3, cooldown=10.0)
log=AttendanceLog("./data/attendance.csv")

cam=Camera(1)
detector=DetectFace(db, recognizer)
detector.set_mode("recognizer")

status, status_util="", 0.0

def show_status(text, seconds=3.0):
    global status, status_util
    status, status_util = text, time.time() + seconds

try:
    for frame in cam.frames():
        face=detector.detect(frame)
        while True:
            try:
                event = detector.events.get_nowait()
            except queue.Empty:
                break
            if event[0] == "match":
                sid = event[1]
                show_status(f"Marked present: {sid}" if log.mark(sid) 
                    else f"{sid}: Already marked today!")
            elif event[0]=="enrolled":
                show_status(f"Enrolled {event[1]} {event[2]} samples")

        if time.time() < status_util:
            cv2.putText(frame, status, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                
        cv2.imshow("Kiosk", face)
        key=cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        elif key== ord("r"):
            detector.set_mode("recognize")
        elif key== ord("d"):
            detector.set_mode("detect")
        elif key== ord("e"):
            sid = input("Student ID to enroll: ").strip()
            if sid:
                detector.start_enrollment(sid, needed=12)
finally:
    detector.stop()
    cam.release()
    cv2.destroyAllWindows()