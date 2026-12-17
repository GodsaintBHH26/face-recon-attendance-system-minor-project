import csv
from datetime import datetime
from pathlib import Path


class AttendanceLog:
    def __init__(self, path="./data/attendance.csv"):
        self.path=Path(path)
        self.today=datetime.now().date()
        self.marked=set()

        if not self.path.exists():
            self.path.write_text("student_id,name,department,date,time\n")
        else:
            with open(self.path, newline="") as f:
                for row in csv.DictReader(f):
                    if row["date"] == str(self.today):
                        self.marked.add(row["student_id"])

    def mark(self, student_id, name="", department=""):
        now=datetime.now()
        if now.date() != self.today:
            self.today=now.date()
            self.marked.clear()

        if student_id in self.marked:
            return False

        with open(self.path, "a", newline="") as f:
            csv.writer(f).writerow([student_id, name, department, now.date(), now.strftime("%H:%M:%S")])
        self.marked.add(student_id)
        return True

    def is_marked(self, student_id):
        if datetime.now().date() != self.today:
            return False
        return str(student_id) in self.marked