import random
from re import L
import time
import numpy as np
from numpy._core.umath import true_divide

RIGHT_EYE=slice(36, 42)
LEFT_EYE=slice(42, 48)

YAW_SIGN={"left":-1, "right":+1}

def _ear(p):
    a=np.linalg.norm(p[1]-p[5])
    b=np.linalg.norm(p[2]-p[4])
    c=np.linalg.norm(p[0]-p[3])
    return (a+b)/(2.0 * c)

class LivenessChecker:
    def __init__(self, challenges=("left", "right"), timeout=6.0, yaw_delta=20.0, ear_thresh=0.2, sim_floor=0.35, lost_grace=1.0, passive=None, passive_thresh=0.7, passive_every=3):
        self.challenges=challenges
        self.timeout=timeout
        self.yaw_delta=yaw_delta
        self.ear_thresh=ear_thresh
        self.sim_floor=sim_floor
        self.lost_grace=lost_grace
        self.passive=passive
        self.passive_thresh=passive_thresh
        self.passive_every=passive_every
        self.active=False

#-------------------------------------------- Control section ---------------------------------------------------- 
    def start(self, sid, embedding, score):
        self.active=True
        self.expected_id=sid
        self.embedding=embedding.copy()
        self.score=score
        self.challenge=random.choice(self.challenges)
        self.t0=self.last_seen=time.time()
        self.base_yaw=None
        self.was_closed=False
        self.frames=0 
        self.passive_scores=[]

    def stop(self):
        self.active=False

    def prompt(self):
        return {
            "left":"Turn head LEFT",
            "right":"Turn head RIGHT",
            "Blink":"Blink once"
            }[self.challenge]

    def lost(self):
        if self.active and time.time() - self.last_seen > self.lost_grace:
            self.active = False
# --------------------------------------------- 

    def update(self, frame, face):
        now=time.time()
        self.last_seen=now

        if now - self.t0 > self.timeout:
            return "fail", "timeout"

        if float(np.dot(face.normed_embedding, self.embedding)) < self.sim_floor:
            return "fail", "different face"

        self.frames +=1
        if self.passive and self.frames % self.passive_every == 0:
            self.passive_scores.append(float(self.passive(frame, face.bbox)))

        if not self._challenge_done(face):
            return "pending",""

        if self.passive:
            if len(self.passive_scores) < 3:
                return "pending",""
            if np.mean(self.passive_scores[-5:]) < self.passive_thresh:
                return "fail", "passive spoof score"
        return "pass", ""

    def _challenge_done(self, face):
        if self.challenge in ("left", "right"):
            if getattr(face, "pose", None) is None:
                return False
            yaw = float(face.pose[1])
            if self.base_yaw is None:
                self.base_yaw=yaw
                return False
            return (yaw-self.base_yaw) * YAW_SIGN[self.challenge] >= self.yaw_delta

        lm=face.landmark_3d_68[:, :2]
        ear=(_ear(lm[RIGHT_EYE]) + _ear(lm[LEFT_EYE]))/2
        if ear < self.ear_thresh:
            self.was_closed=True
        elif self.was_closed:
            return False
        return False