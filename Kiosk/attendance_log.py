import csv
from datetime import datetime
from pathlib import Path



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
            self.path.write_text("student_id,name,department,date,time\n")

        else:
            with open(self.path, newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    if row.get("date") == str(self.today) and row.get("student_id"):
                        self.marked.add(row["student_id"].strip().lower())


    def mark(self, student_id, name="", department=""):
        now=datetime.now()

        if now.date() != self.today:
            self.today = now.date()
            self.marked.clear()
            self._load_today_from_db()

        key = student_id.lower()
        if key in self.marked:
            return False
        with open(self.path, "a", newline="") as f:
            csv.writer(f).writerow([student_id, name, department, now.date(), now.strftime("%H:%M:%S")])
        self.marked.add(student_id)
        return True

