import os
import cv2


class Camera:
    def __init__(self, index=None):
        candidates = []
        if index is not None:
            candidates.append(int(index))
        elif os.environ.get("KIOSK_CAMERA_INDEX") is not None:
            candidates.append(int(os.environ["KIOSK_CAMERA_INDEX"]))
        for fallback in (0, 1):
            if fallback not in candidates:
                candidates.append(fallback)

        self.cap = None
        for idx in candidates:
            cap = cv2.VideoCapture(idx)
            if cap.isOpened():
                self.cap = cap
                self.index = idx
                break
            cap.release()

        if self.cap is None or not self.cap.isOpened():
            raise RuntimeError(f"Could not open any camera (tried indices: {candidates}).")

        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)

    def frames(self):
        while True:
            ok, frame = self.cap.read()
            if not ok:
                break
            yield frame

    def release(self):
        if self.cap is not None:
            self.cap.release()
