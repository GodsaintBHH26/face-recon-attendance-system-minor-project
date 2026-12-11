import numpy as np
from pathlib import Path
import os

class FaceDB:
    def __init__(self, path="./data/embeddings.npz"):
        self.path=Path(path)
        self.ids=np.array([], dtype=str)
        self.embs=np.zeros((0, 512), dtype=np.float32)
        
        if self.path.exists():
            data = np.load(self.path, allow_pickle=False)
            self.ids=data["ids"]
            self.embs = data["embs"].astype(np.float32)
    
    def replace(self, student_id, embeddings):
        keep =self.ids != student_id
        new =np.vstack(embeddings).astype(np.float32)
        self.ids=np.concatenate([self.ids[keep], np.full(len(new), student_id)])
        self.embs=np.vstack([self.embs[keep], new])
        self._save()
    
    def remove(self, student_id):
        keep=self.ids != student_id
        self.ids, self.embs = self.ids[keep], self.embs[keep]
        self._save()
    
    def count(self,student_id):
        return int((self.ids == student_id).sum())
    
    def student_ids(self):
        return sorted(set(self.ids.tolist()))
    
    def _save(self):
        tmp=self.path.with_name(self.path.stem +".tmp.npz")
        with open(tmp, "wb") as f:
            np.savez(f, ids=self.ids, embs=self.embs)
        os.replace(tmp, self.path)
        