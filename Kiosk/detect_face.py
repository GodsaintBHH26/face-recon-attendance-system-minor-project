import os
import queue
import threading
import time
import cv2
from insightface.app import FaceAnalysis

# BGR (BLUE, GREEN, RED)
GREEN = (0, 255, 0)
YELLOW = (0, 200, 255)
RED = (0, 0, 255)
NEUTRAL = (255, 255, 0)


class DetectFace:
    """
        Sent the camera instance as the input here
        db = An instance of the database of the face embeddings to access embeddings
        recognizer = instance of the Recognizer class
    """

    def __init__(self, db, recognizer, min_score=0.6, every_n=0.06, min_face_width=110, det_size=(320, 320), enroll_min_score=0.7, enroll_gap=0.5):
        model_name = os.environ.get("FACE_MODEL_NAME", "buffalo_l")
        self.app = FaceAnalysis(
            name=model_name,
            allowed_modules=["detection", "recognition"],
            providers=["CPUExecutionProvider"]
        )
        self.app.prepare(ctx_id=-1, det_size=det_size)

        self.db=db
        self.recognizer=recognizer
        self.min_score=min_score

        self.cooldown=every_n           # The interval between the frames that are taken to be scanned by the model
        self.min_face_width=min_face_width
        self.enroll_min_score=enroll_min_score
        self.enroll_gap=enroll_gap

        self.mode="detect"
        self.enroll=None
        self.events=queue.Queue()

        self.latest_frame=None
        self.has_new_frame=False
        self.faceV=None                # Stores the drawn data in faceV
        self.lock=threading.Lock()
        self.running=True

        # Creating a thread to distribute the workload and improve the performance of the application
        self.thread= threading.Thread(target=self._worker, daemon=True)
        self.thread.start()

# ---------------------------- Controls section --------------------------------------------
    def set_mode(self, mode):
        normalized = "recognize" if str(mode).lower() in ("recognize", "recognizer") else "detect"
        with self.lock:
            self.mode = normalized
        self.recognizer.reset()

    def start_enrollment(self, student_id, name, department, needed=12):
        with self.lock:
            self.enroll={
                "id":str(student_id),
                "name":name.strip(),
                "department":department.strip(),
                "needed":needed, 
                "samples":[], 
                "last":0.0}

    def cancel_enrollment(self):
        with self.lock:
            self.enroll=None

# ---------------------------- Worker Thread section ------------------------------------------
    def _worker(self):
            while self.running:
                with self.lock:
                    frame=self.latest_frame if self.has_new_frame else None
                    self.has_new_frame = False
                    mode=self.mode
                    enroll=self.enroll

                if frame is None:
                    time.sleep(0.01)
                    continue

                faces = self.app.get(frame, max_num=1)
                face=faces[0] if faces and faces[0].det_score > self.min_score else None

                text, color, bbox = "", NEUTRAL, None
                if face is None:
                    self.recognizer.reset()
                else:
                    bbox=face.bbox.astype(int)
                    width=face.bbox[2] - face.bbox[0]
                    if width < self.min_face_width:
                        self.recognizer.reset()
                        text, color = "Move closer", YELLOW
                    elif enroll is not None:
                        text, color = self._enroll_step(face, enroll)
                    elif mode == "recognize":
                        text, color = self._recognize_step(face)
                    else:
                        text=f"{face.det_score:.2f}"

                with self.lock:
                    self.faceV=None if bbox is None else (bbox, text, color)

                if self.cooldown > 0:
                    time.sleep(self.cooldown)

    def _recognize_step(self, face):
        sid, score, confirmed = self.recognizer.update(face.normed_embedding)
        if confirmed is not None:
            self.events.put(("match", confirmed, score))
        if sid is not None:
            label=self.db.get_meta(sid)["name"] or sid
            return f"{label} {score:.2f}", GREEN
        return f"Unknown {score:.2f}", RED

    def _enroll_step(self, face, e):
        now=time.time()
        if face.det_score >= self.enroll_min_score and now - e["last"] >= self.enroll_gap:
            e["samples"].append(face.normed_embedding.copy())
            e["last"]=now
            n=len(e["samples"])
            self.events.put(("enroll_sample", e["id"], n, e["needed"], e["name"]))
            if n>= e["needed"]:
                self.db.replace(e["id"], e["samples"], name=e["name"], department=e["department"])
                self.events.put(("enrolled", e["id"], n))
                with self.lock:
                    self.enroll = None
                return "Enrolled", GREEN
        return f"Enrolling {len(e['samples'])}/{e['needed']}", YELLOW


# ----------------------- UI functions ------------------------------------
    def detect(self, frame):
        with self.lock:
            self.latest_frame=frame.copy()
            self.has_new_frame=True
            view=self.faceV

        self.draw(frame=frame, faceV=view)
        return frame


    def draw(self, frame, faceV):
        if faceV is None:
            return
        bbox, text, color=faceV
        cv2.rectangle(frame, (bbox[0], bbox[1]), (bbox[2], bbox[3]), color, 2)
        cv2.putText(frame, text, (bbox[0], bbox[1] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

    def stop(self):
        self.running=False
        self.thread.join(timeout=1.0)
