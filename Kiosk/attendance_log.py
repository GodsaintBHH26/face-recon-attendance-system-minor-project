import csv
from datetime import datetime
from pathlib import Path

from db import KIOSK_DIR, ensure_kiosk_tables, get_connection


class AttendanceLog:
    """Logs daily attendance directly to PostgreSQL and local CSV cache."""

    def __init__(self, path=None):
        default_path = KIOSK_DIR / "data" / "attendance.csv"
        self.path = Path(path) if path else default_path
        if not self.path.is_absolute():
            self.path = (KIOSK_DIR / self.path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)

        self.today = datetime.now().date()
        self.marked = set()

        if not self.path.exists():
            self.path.write_text("student_id,date,time\n", encoding="utf-8")
        else:
            with open(self.path, newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    if row.get("date") == str(self.today) and row.get("student_id"):
                        self.marked.add(row["student_id"].strip().lower())

        self._load_today_from_db()

    def _load_today_from_db(self):
        conn = get_connection()
        if conn is None:
            return
        try:
            ensure_kiosk_tables(conn)
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT student_id, student_name FROM attendance_logs WHERE date = %s",
                    (self.today,),
                )
                for sid, sname in cur.fetchall():
                    if sid:
                        self.marked.add(str(sid).strip().lower())
                    if sname:
                        self.marked.add(str(sname).strip().lower())
        except Exception:
            pass
        finally:
            conn.close()

    def _resolve_student_name(self, conn, student_id):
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
        return student_id

    def mark(self, student_id, source="kiosk"):
        student_id = str(student_id).strip()
        now = datetime.now()
        if now.date() != self.today:
            self.today = now.date()
            self.marked.clear()
            self._load_today_from_db()

        key = student_id.lower()
        if key in self.marked:
            return False

        time_str = now.strftime("%H:%M:%S")

        # Direct PostgreSQL write with daily deduplication
        conn = get_connection()
        if conn is not None:
            try:
                ensure_kiosk_tables(conn)
                student_name = self._resolve_student_name(conn, student_id)
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        SELECT id FROM attendance_logs
                        WHERE date = %s
                          AND (LOWER(COALESCE(student_id, '')) = LOWER(%s)
                               OR LOWER(student_name) = LOWER(%s)
                               OR LOWER(student_name) = LOWER(%s))
                        LIMIT 1
                        """,
                        (self.today, student_id, student_id, student_name),
                    )
                    if cur.fetchone():
                        self.marked.add(key)
                        return False

                    cur.execute(
                        """
                        INSERT INTO attendance_logs (student_id, student_name, date, time, status, source)
                        VALUES (%s, %s, %s, %s, 'Present', %s)
                        """,
                        (student_id, student_name, self.today, time_str, source),
                    )
                conn.commit()
                self.marked.add(student_name.lower())
            except Exception:
                pass
            finally:
                conn.close()

        # Local CSV sync
        with open(self.path, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([student_id, self.today, time_str])
        self.marked.add(key)
        return True
