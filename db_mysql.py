import os
import sqlite3

DB_FILE = os.getenv("SQLITE_DB_FILE", "studybuddy.db")

SUBJECTS = [
    "Python Programming",
    "Web Development",
    "Data Structures & Algorithms",
    "Machine Learning",
    "Java Programming",
    "Database & MySQL",
    "React.js",
    "Cloud Computing (AWS)",
]


def get_conn():
    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_tables():
    conn = get_conn()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS students (
        student_id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_name TEXT,
        student_email TEXT UNIQUE,
        student_password TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS subjects (
        subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
        subject_name TEXT UNIQUE
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS enrollments (
        enrollment_id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER,
        subject_id INTEGER,
        duration_type TEXT,
        enrolled_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
        FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS master_plans (
        plan_id INTEGER PRIMARY KEY AUTOINCREMENT,
        subject_id INTEGER,
        day_number INTEGER,
        topic TEXT,
        youtube_link TEXT,
        duration_type TEXT,
        FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS study_plans (
        plan_id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER,
        subject_id INTEGER,
        day_number INTEGER,
        topic TEXT,
        completed INTEGER DEFAULT 0,
        youtube_link TEXT,
        duration_type TEXT,
        FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
        FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS analytics (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER,
        study_date DATE,
        hours_spent INTEGER,
        FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
    )
    """)

    for subject in SUBJECTS:
        cur.execute("INSERT OR IGNORE INTO subjects (subject_name) VALUES (?)", (subject,))

    conn.commit()
    cur.close()
    conn.close()


if __name__ == "__main__":
    create_tables()
    print(f"SQLite database ready at {DB_FILE}.")
