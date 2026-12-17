import time
from collections import deque
import numpy as np

class Recognizer:
    def __init__(self, db, threshold=0.45, margin=0.05, confirm=3, cooldown=10.0):
        self.db=db
        self.threshold=threshold
        self.margin=margin
        self.cooldown=cooldown
        self.recent=deque(maxlen=confirm)
        self.last_confirmed={}
        
    def reset(self):
        self.recent.clear()
    
    def match(self, emb):
        db=self.db
        if len(db.ids)==0:
            return None, 0.0
        
        sims=db.embs @ emb
        best= {str(sid): float(sims[db.ids == sid].max()) for sid in np.unique(db.ids)}
        ranked = sorted(best.items(), key=lambda kv: kv[1], reverse=True)
        
        top_id, top=ranked[0]
        second=ranked[1][1] if len(ranked)>1 else -1.0
        if top >=self.threshold and (top - second) >=self.margin:
            return top_id, top
        return None, top
    
    def update(self, emb):
        sid, score= self.match(emb)
        self.recent.append(sid)
        
        confirmed=None
        if (
            sid is not None
            and len(self.recent) == self.recent.maxlen
            and all(r==sid for r in self.recent)
        ):
            now = time.time()
            if now - self.last_confirmed.get(sid, 0.0) >= self.cooldown:
                self.last_confirmed[sid]=now
                confirmed=sid
        return sid, score, confirmed

    def forget(self, sid):
        self.last_confirmed.pop(str(sid), None)