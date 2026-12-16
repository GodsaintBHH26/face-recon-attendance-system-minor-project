import json
import os
import sys
import warnings
from datetime import datetime
from pathlib import Path

warnings.filterwarnings("ignore")

KIOSK_DIR = Path(__file__).resolve().parent
if str(KIOSK_DIR) not in sys.path:
    sys.path.insert(0, str(KIOSK_DIR))

import cv2
from insightface.app import FaceAnalysis

from attendance_log import AttendanceLog
from db import get_connection
from facedb import FaceDB
from recognizer import Recognizer


def _load_face_app():
    model_name = os.environ.get("FACE_MODEL_NAME", "buffalo_l")
    app = FaceAnalysis(
        name=model_name,
        allowed_modules=["detection", "recognition"],
        providers=["CPUExecutionProvider"],
    )
    app.prepare(ctx_id=-1, det_size=(640, 640))
    return app


def _resolve_display_name(student_id):
    conn = get_connection()
    if conn is None:
        return student_id
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT name FROM users WHERE roll_no = %s OR LOWER(name) = LOWER(%s) LIMIT 1",
                (student_id, student_id),
            )
            row = cur.fetchone()
            if row and row[0]:
                return str(row[0]).strip()
    except Exception:
        pass
    finally:
        conn.close()
    return student_id


def cmd_recognize(image_path):
    if not os.path.exists(image_path):
        print(json.dumps({"success": False, "error": f"Image not found: {image_path}"}))
        return

    img = cv2.imread(image_path)
    if img is None:
        print(json.dumps({"success": False, "error": "Failed to decode input image"}))
        return

    threshold = float(os.environ.get("FACE_SIMILARITY_THRESHOLD", "0.45"))
    db = FaceDB()
    recognizer = Recognizer(db, threshold=threshold, margin=0.05, confirm=1, cooldown=0.0)
    log = AttendanceLog()
    app = _load_face_app()

    faces = app.get(img)
    results = []
    time_str = datetime.now().strftime("%H:%M:%S")

    for face in faces:
        bbox = face.bbox.astype(int).tolist()
        sid, score = recognizer.match(face.normed_embedding)
        matched = sid is not None
        was_logged = False
        display_name = "Unknown"

        if matched:
            was_logged = log.mark(sid, source="web")
            display_name = _resolve_display_name(sid)

        results.append(
            {
                "student_id": sid if matched else None,
                "name": display_name,
                "matched": matched,
                "similarity": round(float(score), 3),
                "bbox": bbox,
                "logged": was_logged,
                "time": time_str,
            }
        )

    print(
        json.dumps(
            {
                "success": True,
                "engine": "Kiosk (buffalo_l)",
                "faces_detected": len(faces),
                "results": results,
            }
        )
    )


def cmd_enroll_image(student_id, image_path):
    if not os.path.exists(image_path):
        print(json.dumps({"success": False, "error": f"Image not found: {image_path}"}))
        return

    img = cv2.imread(image_path)
    if img is None:
        print(json.dumps({"success": False, "error": "Failed to decode input image"}))
        return

    app = _load_face_app()
    faces = app.get(img)
    if not faces:
        print(json.dumps({"success": False, "error": "No face detected in image"}))
        return

    face = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
    db = FaceDB()
    db.replace(student_id, [face.normed_embedding.copy()])

    emb_list = face.normed_embedding.tolist()
    print(
        json.dumps(
            {
                "success": True,
                "student_id": str(student_id),
                "embedding": emb_list,
                "bbox": face.bbox.astype(int).tolist(),
                "dimension": len(emb_list),
                "samples_count": db.count(student_id),
            }
        )
    )


def cmd_remove(student_id):
    db = FaceDB()
    db.remove(student_id)
    print(json.dumps({"success": True, "student_id": str(student_id)}))


def cmd_status():
    db = FaceDB()
    conn = get_connection()
    db_connected = conn is not None
    if conn is not None:
        conn.close()

    print(
        json.dumps(
            {
                "success": True,
                "model": os.environ.get("FACE_MODEL_NAME", "buffalo_l"),
                "db_connected": db_connected,
                "enrolled": db.summary(),
                "total_enrolled": len(db.student_ids()),
            }
        )
    )


def main():
    if len(sys.argv) < 2:
        print(json.dumps({"success": False, "error": "Usage: kiosk_cli.py <recognize|enroll-image|remove|status> ..."}))
        return

    cmd = sys.argv[1]
    if cmd == "recognize" and len(sys.argv) >= 3:
        cmd_recognize(sys.argv[2])
    elif cmd == "enroll-image" and len(sys.argv) >= 4:
        cmd_enroll_image(sys.argv[2], sys.argv[3])
    elif cmd == "remove" and len(sys.argv) >= 3:
        cmd_remove(sys.argv[2])
    elif cmd == "status":
        cmd_status()
    else:
        print(json.dumps({"success": False, "error": f"Invalid arguments for command: {cmd}"}))


if __name__ == "__main__":
    main()

