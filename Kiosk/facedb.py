import json
import os
from pathlib import Path
import numpy as np

from db import KIOSK_DIR, ensure_kiosk_tables, get_connection


class FaceDB:
    """Stores 512-dim normalized face embeddings in PostgreSQL + local .npz cache."""

    def __init__(self, path=None):
        default_path = KIOSK_DIR / "data" / "embeddings.npz"
        self.path = Path(path) if path else default_path
        if not self.path.is_absolute():
            self.path = (KIOSK_DIR / self.path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)

        self.ids = np.array([], dtype=str)
        self.embs = np.zeros((0, 512), dtype=np.float32)

        if self.path.exists():
            data = np.load(self.path, allow_pickle=False)
            self.ids = data["ids"].astype(str)
            self.embs = data["embs"].astype(np.float32)

        self._sync_from_db()

    def _sync_from_db(self):
        conn = get_connection()
        if conn is None:
            return
        try:
            ensure_kiosk_tables(conn)
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT student_id, embedding FROM kiosk_embeddings ORDER BY id ASC"
                )
                rows = cur.fetchall()

            if rows:
                db_ids = []
                db_embs = []
                for sid, emb in rows:
                    vec = emb if isinstance(emb, list) else json.loads(emb)
                    if len(vec) == 512:
                        db_ids.append(str(sid))
                        db_embs.append(vec)
                if db_ids:
                    self.ids = np.array(db_ids, dtype=str)
                    self.embs = np.array(db_embs, dtype=np.float32)
                    self._save_local()
            elif len(self.ids) > 0:
                # Seed PostgreSQL from existing local embeddings.npz on first connection
                self._write_all_to_db(conn)
        except Exception:
            pass
        finally:
            conn.close()

    def _write_all_to_db(self, conn):
        model_name = os.environ.get("FACE_MODEL_NAME", "buffalo_l")
        with conn.cursor() as cur:
            for sid, emb in zip(self.ids.tolist(), self.embs.tolist()):
                cur.execute(
                    "INSERT INTO kiosk_embeddings (student_id, embedding, model_name) VALUES (%s, %s::jsonb, %s)",
                    (str(sid), json.dumps(emb), model_name),
                )
        conn.commit()

    def replace(self, student_id, embeddings):
        student_id = str(student_id).strip()
        keep = self.ids != student_id
        new = np.vstack(embeddings).astype(np.float32)
        self.ids = np.concatenate([self.ids[keep], np.full(len(new), student_id, dtype=str)])
        self.embs = np.vstack([self.embs[keep], new]) if len(self.embs[keep]) > 0 else new
        self._save_local()

        conn = get_connection()
        if conn is not None:
            try:
                ensure_kiosk_tables(conn)
                model_name = os.environ.get("FACE_MODEL_NAME", "buffalo_l")
                with conn.cursor() as cur:
                    cur.execute(
                        "DELETE FROM kiosk_embeddings WHERE student_id = %s",
                        (student_id,),
                    )
                    for vec in new.tolist():
                        cur.execute(
                            "INSERT INTO kiosk_embeddings (student_id, embedding, model_name) VALUES (%s, %s::jsonb, %s)",
                            (student_id, json.dumps(vec), model_name),
                        )
                    # Keep representative embedding synced on users table if matching user exists
                    cur.execute(
                        """
                        UPDATE users
                        SET embedding = %s::jsonb
                        WHERE roll_no = %s OR LOWER(name) = LOWER(%s)
                        """,
                        (json.dumps(new[0].tolist()), student_id, student_id),
                    )
                conn.commit()
            except Exception:
                pass
            finally:
                conn.close()

    def remove(self, student_id):
        student_id = str(student_id).strip()
        keep = self.ids != student_id
        self.ids, self.embs = self.ids[keep], self.embs[keep]
        self._save_local()

        conn = get_connection()
        if conn is not None:
            try:
                ensure_kiosk_tables(conn)
                with conn.cursor() as cur:
                    cur.execute(
                        "DELETE FROM kiosk_embeddings WHERE student_id = %s",
                        (student_id,),
                    )
                conn.commit()
            except Exception:
                pass
            finally:
                conn.close()

    def count(self, student_id):
        return int((self.ids == str(student_id)).sum())

    def student_ids(self):
        return sorted(set(self.ids.tolist()))

    def summary(self):
        return {sid: self.count(sid) for sid in self.student_ids()}

    def _save_local(self):
        tmp = self.path.with_name(self.path.stem + ".tmp.npz")
        with open(tmp, "wb") as f:
            np.savez(f, ids=self.ids, embs=self.embs)
        os.replace(tmp, self.path)

    def _save(self):
        self._save_local()
