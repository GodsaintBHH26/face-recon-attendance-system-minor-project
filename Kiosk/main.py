import argparse
import os
import queue
import time
import cv2

from attendance_log import AttendanceLog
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
