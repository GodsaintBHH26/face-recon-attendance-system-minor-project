
from dotenv import load_dotenv
import csv
import os
import psycopg2
from psycopg2.extras import execute_values
import sys
from datetime import datetime

load_dotenv()

DEFAULT_CSV=os.getenv("ATTENDANCE_CSV", "./data/attendance.csv")

def read_rows(csv_path):
    valid, invalid = [], 0
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        for line_no, row in enumerate(csv.DictReader(f), start=2):
            try:
                student_id=row["student_id"].strip()
                if not student_id:
                    raise ValueError("empty student_id")
                student_name = row["name"].strip()
                if not student_name:
                    raise ValueError("empty name")
                date=datetime.strptime(row["date"].strip(), "%Y-%m-%d").date()
                time=datetime.strptime(row["time"].strip(), "%H:%M:%S").time()
                valid.append((student_id, date, time, student_name))
            except (KeyError, AttributeError, ValueError) as e:
                invalid+=1
                print(f"Skipping CSV line {line_no}:{e}")
    valid.sort(key=lambda r:(r[1], r[2]))
    return valid, invalid

def sync_csv(csv_path=DEFAULT_CSV, db_url=None):
    db_url = db_url or os.getenv("DATABASE_URL")
    if not db_url:
        raise RuntimeError("DATABASE_URL not set (check your .env file)")
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"CSV not found: {csv_path}")

    rows, invalid = read_rows(csv_path)
    if not rows:
        return {"inserted":0, "already_present":0, "invalid":invalid}

    conn= psycopg2.connect(db_url, connect_timeout=10)
    try:
        with conn, conn.cursor() as cur:
            inserted = execute_values(cur,
               """
               INSERT INTO attendance_logs (student_id, date, time, student_name)
               VALUES %s
               ON CONFLICT (student_id, date) DO NOTHING
               RETURNING student_id
               """,
               rows,
               page_size=1000, 
               fetch=True)
    finally:
        conn.close()

    return {
        "inserted":len(inserted),
        "already_present": len(rows)-len(inserted),
        "invalid":invalid,
    }

def main():
    csv_path= sys.argv[1] if len(sys.argv) > 1 else DEFAULT_CSV
    try:
        result= sync_csv(csv_path)
    except psycopg2.OperationalError as e:
        print("Could not connect to the database. Check your internet and DATABASE_URL.")
        print(e)
        sys.exit(1)
    except Exception as e:
        print(f"sync failed: {e}")
        sys.exit(1)

    print(
        f"Done, New: {result['inserted']}, "
        f"already in database: {result['already_present']}, "
        f"invalid rows skipped: {result['invalid']}"
    )

if __name__ == "__main__":
    main()