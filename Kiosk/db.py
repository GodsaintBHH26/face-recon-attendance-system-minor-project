import os
from pathlib import Path
from dotenv import load_dotenv

try:
    import psycopg2
except ImportError:
    psycopg2 = None

KIOSK_DIR = Path(__file__).resolve().parent
ROOT_DIR = KIOSK_DIR.parent

for env_path in (KIOSK_DIR / ".env", ROOT_DIR / "server" / ".env", ROOT_DIR / ".env"):
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)


def get_connection():
    """Return a PostgreSQL connection using env config, or None if unavailable."""
    if psycopg2 is None:
        return None

    dsn = os.environ.get("DATABASE_URL")
    try:
        if dsn:
            return psycopg2.connect(dsn, connect_timeout=3)
        if os.environ.get("PGHOST") or os.environ.get("PGUSER"):
            return psycopg2.connect(
                host=os.environ.get("PGHOST", "localhost"),
                port=int(os.environ.get("PGPORT", 5432)),
                dbname=os.environ.get("PGDATABASE", "attendance_db"),
                user=os.environ.get("PGUSER", "postgres"),
                password=os.environ.get("PGPASSWORD", ""),
                connect_timeout=3,
            )
    except Exception:
        return None
    return None


def ensure_kiosk_tables(conn):
    """Ensure Kiosk-managed and shared PostgreSQL tables exist."""
    if conn is None:
        return
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS kiosk_embeddings (
                id SERIAL PRIMARY KEY,
                student_id VARCHAR(100) NOT NULL,
                embedding JSONB NOT NULL,
                model_name VARCHAR(64) DEFAULT 'buffalo_l',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_kiosk_embeddings_sid ON kiosk_embeddings(student_id);

            CREATE TABLE IF NOT EXISTS attendance_logs (
                id SERIAL PRIMARY KEY,
                student_id VARCHAR(100),
                student_name VARCHAR(255) NOT NULL,
                date DATE NOT NULL,
                time VARCHAR(50) NOT NULL,
                status VARCHAR(50) DEFAULT 'Present',
                source VARCHAR(50) DEFAULT 'kiosk',
                photo_url TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            ALTER TABLE attendance_logs ADD COLUMN IF NOT EXISTS student_id VARCHAR(100);
            ALTER TABLE attendance_logs ADD COLUMN IF NOT EXISTS source VARCHAR(50) DEFAULT 'kiosk';
            """
        )
    conn.commit()

