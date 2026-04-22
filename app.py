import os
import time
import sqlite3
from datetime import date, timedelta
from flask import Flask, render_template, request, redirect, url_for, session, jsonify

# Load .env file if present (no extra deps - simple parse)
_env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
if os.path.exists(_env_path):
    with open(_env_path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                k, v = k.strip(), v.strip().strip("'\"").strip()
                if k and k not in os.environ:
                    os.environ[k] = v

DB_FILE = os.getenv("SQLITE_DB_FILE", "studybuddy.db")


class SQLiteCursorCompat:
    def __init__(self, cursor, dictionary=False):
        self._cursor = cursor
        self._dictionary = dictionary

    @staticmethod
    def _convert_query(query):
        return query.replace("%s", "?")

    def execute(self, query, params=None):
        converted = self._convert_query(query)
        if params is None:
            return self._cursor.execute(converted)
        return self._cursor.execute(converted, params)

    def fetchone(self):
        row = self._cursor.fetchone()
        if row is None:
            return None
        if self._dictionary:
            return dict(row)
        return row

    def fetchall(self):
        rows = self._cursor.fetchall()
        if self._dictionary:
            return [dict(row) for row in rows]
        return rows

    @property
    def rowcount(self):
        return self._cursor.rowcount

    @property
    def lastrowid(self):
        return self._cursor.lastrowid

    def close(self):
        self._cursor.close()


class SQLiteConnectionCompat:
    def __init__(self, conn):
        self._conn = conn

    def cursor(self, dictionary=False):
        return SQLiteCursorCompat(self._conn.cursor(), dictionary=dictionary)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()

try:
    import google.generativeai as genai
    from google.generativeai.protos import Content, Part
except ImportError:  # handled in /api/aichat route
    genai = None
    Content = Part = None

app = Flask(__name__)
app.secret_key = 'AIzaSyA4HXnOacx7zEU2F6a0CUswOgE2NWusl3o'

# ---------- CONFIG ----------
# Key from: GEMINI_API_KEY or GEMINI_KEY (env var or .env file)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_KEY") or "AIzaSyA4HXnOacx7zEU2F6a0CUswOgE2NWusl3o"
# gemini-2.5-flash has better free tier; or gemini-2.5-flash-lite for highest limits
GEMINI_MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
_gemini_model = None

CHAT_HISTORY_LIMIT = 30


def _save_chat_message(student_id, role, content):
    """Save a chat message to the database."""
    if not student_id:
        return
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO chat_messages (student_id, role, content) VALUES (?, ?, ?)",
        (student_id, role, content)
    )
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM chat_messages WHERE student_id = ?", (student_id,))
    count = cur.fetchone()[0]
    if count > CHAT_HISTORY_LIMIT:
        cur.execute("""
            DELETE FROM chat_messages WHERE id IN (
                SELECT id FROM (SELECT id FROM chat_messages WHERE student_id = ? ORDER BY id ASC LIMIT ?)
            )
        """, (student_id, count - CHAT_HISTORY_LIMIT))
        conn.commit()
    cur.close()
    conn.close()


def _load_chat_history(student_id):
    """Load last 30 messages from DB, return list of {role, parts: [content]}."""
    if not student_id:
        return []
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    cur.execute(
        "SELECT role, content FROM chat_messages WHERE student_id = ? ORDER BY id ASC LIMIT ?",
        (student_id, CHAT_HISTORY_LIMIT)
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return [{"role": row["role"], "parts": [row["content"]]} for row in rows]


def _clear_chat_db(student_id):
    """Delete all chat messages for the student."""
    if not student_id:
        return
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute("DELETE FROM chat_messages WHERE student_id = ?", (student_id,))
    conn.commit()
    cur.close()
    conn.close()


def _log_chat_message(student_id):
    """Increment chat message count for today."""
    if not student_id:
        return
    today = date.today()
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO ai_chat_log (student_id, log_date, messages_count) VALUES (?, ?, 1) "
        "ON CONFLICT(student_id, log_date) DO UPDATE SET messages_count = messages_count + 1",
        (student_id, today)
    )
    conn.commit()
    cur.close()
    conn.close()


# ---------- DB CONNECTION ----------
def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return SQLiteConnectionCompat(conn)


def init_db():
    conn = sqlite3.connect(DB_FILE)
    conn.execute("PRAGMA foreign_keys = ON")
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

    cur.execute("""
    CREATE TABLE IF NOT EXISTS ai_chat_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        log_date DATE NOT NULL,
        messages_count INTEGER DEFAULT 0,
        FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
        UNIQUE(student_id, log_date)
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS chat_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        role TEXT NOT NULL,
        content TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
    )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_chat_messages_student ON chat_messages(student_id)")

    subjects = [
        "Python Programming",
        "Web Development",
        "Data Structures & Algorithms",
        "Machine Learning",
        "Java Programming",
        "Database & MySQL",
        "React.js",
        "Cloud Computing (AWS)",
    ]
    for subject in subjects:
        cur.execute("INSERT OR IGNORE INTO subjects (subject_name) VALUES (?)", (subject,))

    # Master plans for Python (subject_id=1) - 2_weeks, 1_month, 3_months
    master_plans = [
        (1, "2_weeks", 1, "Introduction to Python", "https://youtu.be/rfscVS0vtbw"),
        (1, "2_weeks", 2, "Variables and Data Types", "https://youtu.be/kqtD5dpn9C8"),
        (1, "2_weeks", 3, "Input and Output", "https://youtu.be/YfO28Ihehbk"),
        (1, "2_weeks", 4, "Operators", "https://youtu.be/vLqTf2b6GZw"),
        (1, "2_weeks", 5, "Conditional Statements (if-else)", "https://youtu.be/f4KOjWS_KZs"),
        (1, "2_weeks", 6, "Loops (for, while)", "https://youtu.be/6iF8Xb7Z3wQ"),
        (1, "2_weeks", 7, "Break and Continue", "https://youtu.be/FZz9cF4nK-s"),
        (1, "2_weeks", 8, "Lists", "https://youtu.be/Eaz5e6M8tL4"),
        (1, "2_weeks", 9, "Tuples and Sets", "https://youtu.be/5R1EOgZ0X7E"),
        (1, "2_weeks", 10, "Dictionaries", "https://youtu.be/daefaLgNkw0"),
        (1, "2_weeks", 11, "Functions", "https://youtu.be/NSbOtYzIQI0"),
        (1, "2_weeks", 12, "Lambda Functions", "https://youtu.be/25ovCm9jKfA"),
        (1, "2_weeks", 13, "Modules and Packages", "https://youtu.be/CqvZ3vGoGs0"),
        (1, "2_weeks", 14, "Mini Project & Revision", "https://youtu.be/8ext9G7xspg"),
        (1, "1_month", 1, "Introduction to Python", "https://youtu.be/rfscVS0vtbw"),
        (1, "1_month", 2, "Variables and Data Types", "https://youtu.be/kqtD5dpn9C8"),
        (1, "1_month", 3, "Input and Output", "https://youtu.be/YfO28Ihehbk"),
        (1, "1_month", 4, "Operators", "https://youtu.be/vLqTf2b6GZw"),
        (1, "1_month", 5, "Conditional Statements (if-else)", "https://youtu.be/f4KOjWS_KZs"),
        (1, "1_month", 6, "Loops (for, while)", "https://youtu.be/6iF8Xb7Z3wQ"),
        (1, "1_month", 7, "Break and Continue", "https://youtu.be/FZz9cF4nK-s"),
        (1, "1_month", 8, "Lists", "https://youtu.be/Eaz5e6M8tL4"),
        (1, "1_month", 9, "Tuples", "https://youtu.be/5R1EOgZ0X7E"),
        (1, "1_month", 10, "Sets", "https://youtu.be/5R1EOgZ0X7E"),
        (1, "1_month", 11, "Dictionaries", "https://youtu.be/daefaLgNkw0"),
        (1, "1_month", 12, "Functions", "https://youtu.be/NSbOtYzIQI0"),
        (1, "1_month", 13, "Lambda Functions", "https://youtu.be/25ovCm9jKfA"),
        (1, "1_month", 14, "Modules and Packages", "https://youtu.be/CqvZ3vGoGs0"),
        (1, "1_month", 15, "File Handling", "https://youtu.be/Uh2ebFW8OYM"),
        (1, "1_month", 16, "Exceptions", "https://youtu.be/NIWwJbo-9_8"),
        (1, "1_month", 17, "Object-Oriented Programming", "https://youtu.be/JeznW_7DlB0"),
        (1, "1_month", 18, "Classes & Objects", "https://youtu.be/JeznW_7DlB0"),
        (1, "1_month", 19, "Inheritance & Polymorphism", "https://youtu.be/rw6RCww-D2g"),
        (1, "1_month", 20, "Modules & Packages", "https://youtu.be/CqvZ3vGoGs0"),
        (1, "1_month", 21, "Decorators", "https://youtu.be/FsAPt_9Bf3U"),
        (1, "1_month", 22, "Generators", "https://youtu.be/bD05uGo_sVI"),
        (1, "1_month", 23, "Regular Expressions", "https://youtu.be/K8L6KVGG-7o"),
        (1, "1_month", 24, "Virtual Environments", "https://youtu.be/N5vscPTWKOk"),
        (1, "1_month", 25, "pip & Libraries", "https://youtu.be/hEGP2zXBll0"),
        (1, "1_month", 26, "Working with CSV/JSON", "https://youtu.be/9N6a-VLBa2I"),
        (1, "1_month", 27, "Python Standard Library Overview", "https://youtu.be/0oTh1CXRaQ0"),
        (1, "1_month", 28, "Mini Project & Revision", "https://youtu.be/8ext9G7xspg"),
        (1, "1_month", 29, "Revision", "https://youtu.be/8ext9G7xspg"),
        (1, "1_month", 30, "Practice Exercises", "https://youtu.be/8ext9G7xspg"),
        (1, "3_months", 1, "Introduction to Python", "https://youtu.be/rfscVS0vtbw"),
        (1, "3_months", 2, "Variables and Data Types", "https://youtu.be/kqtD5dpn9C8"),
        (1, "3_months", 3, "Input and Output", "https://youtu.be/YfO28Ihehbk"),
        (1, "3_months", 4, "Operators", "https://youtu.be/vLqTf2b6GZw"),
        (1, "3_months", 5, "Conditional Statements (if-else)", "https://youtu.be/f4KOjWS_KZs"),
        (1, "3_months", 6, "Loops (for, while)", "https://youtu.be/6iF8Xb7Z3wQ"),
        (1, "3_months", 7, "Break and Continue", "https://youtu.be/FZz9cF4nK-s"),
        (1, "3_months", 8, "Lists & Tuples", "https://youtu.be/Eaz5e6M8tL4"),
        (1, "3_months", 9, "Sets & Dictionaries", "https://youtu.be/5R1EOgZ0X7E"),
        (1, "3_months", 10, "Functions & Lambda", "https://youtu.be/NSbOtYzIQI0"),
        (1, "3_months", 11, "Modules & Packages", "https://youtu.be/CqvZ3vGoGs0"),
        (1, "3_months", 12, "File Handling", "https://youtu.be/Uh2ebFW8OYM"),
        (1, "3_months", 13, "Exceptions", "https://youtu.be/NIWwJbo-9_8"),
        (1, "3_months", 14, "OOP Basics", "https://youtu.be/JeznW_7DlB0"),
        (1, "3_months", 15, "Classes & Objects", "https://youtu.be/JeznW_7DlB0"),
        (1, "3_months", 16, "Inheritance", "https://youtu.be/rw6RCww-D2g"),
        (1, "3_months", 17, "Polymorphism", "https://youtu.be/rw6RCww-D2g"),
        (1, "3_months", 18, "Decorators", "https://youtu.be/FsAPt_9Bf3U"),
        (1, "3_months", 19, "Generators", "https://youtu.be/bD05uGo_sVI"),
        (1, "3_months", 20, "Regular Expressions", "https://youtu.be/K8L6KVGG-7o"),
        (1, "3_months", 21, "Virtual Environments", "https://youtu.be/N5vscPTWKOk"),
        (1, "3_months", 22, "pip & Libraries", "https://youtu.be/hEGP2zXBll0"),
        (1, "3_months", 23, "Working with CSV/JSON", "https://youtu.be/9N6a-VLBa2I"),
        (1, "3_months", 24, "Python Standard Library Overview", "https://youtu.be/0oTh1CXRaQ0"),
        (1, "3_months", 25, "Project Planning", "https://youtu.be/8ext9G7xspg"),
        (1, "3_months", 26, "Mini Project Part 1", "https://youtu.be/8ext9G7xspg"),
        (1, "3_months", 27, "Mini Project Part 2", "https://youtu.be/8ext9G7xspg"),
        (1, "3_months", 28, "Revision", "https://youtu.be/8ext9G7xspg"),
        (1, "3_months", 29, "Practice Exercises", "https://youtu.be/8ext9G7xspg"),
        (1, "3_months", 30, "Final Project & Review", "https://youtu.be/8ext9G7xspg"),
    ]
    cur.execute("SELECT COUNT(*) FROM master_plans WHERE subject_id = 1")
    if cur.fetchone()[0] == 0:
        for subj_id, dur, day_num, topic, link in master_plans:
            cur.execute(
                "INSERT INTO master_plans (subject_id, duration_type, day_number, topic, youtube_link) VALUES (?,?,?,?,?)",
                (subj_id, dur, day_num, topic, link)
            )

    conn.commit()
    cur.close()
    conn.close()


@app.errorhandler(sqlite3.Error)
def handle_db_error(exc):
    is_api = request.path.startswith("/api/")
    message = "Database unavailable. Verify local SQLite file is accessible."
    if is_api:
        return jsonify({"error": message, "details": str(exc)}), 503
    return f"{message} ({exc})", 503







def get_gemini_model():
    """
    Lazily configure and return a Gemini model instance.
    """
    global _gemini_model
    if _gemini_model is not None:
        return _gemini_model

    if not GEMINI_API_KEY or genai is None:
        return None

    try:
        genai.configure(api_key=GEMINI_API_KEY)
        model_name = GEMINI_MODEL_NAME
        if not model_name.startswith("models/"):
            model_name = f"models/{model_name}"
        _gemini_model = genai.GenerativeModel(model_name)
        return _gemini_model
    except Exception:
        return None

# ---------- ROUTES ----------
@app.route("/")
def home():
    if "user" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("gotoLogin"))


@app.route("/landing")
def landing():
    return render_template("landing.html")

@app.route("/gotoLogin")
def gotoLogin():
    return render_template("login.html")

@app.route("/login", methods=["POST"])
def login():
    email = request.form["email"]
    password = request.form["password"]

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    cur.execute(
        "SELECT * FROM students WHERE student_email=%s AND student_password=%s",
        (email, password)
    )
    user = cur.fetchone()

    cur.close()
    conn.close()

    if not user:
        return "Invalid credentials"

    session["user"] = email
    session["student_id"] = user["student_id"]
    return redirect(url_for("dashboard"))



@app.route("/api/dashboard")
def dashboard_data():
    student_id = session.get("student_id")  # or pass it from frontend
    if not student_id:
        return jsonify({"error": "Not logged in"}), 401

    conn = get_db()
    cur = conn.cursor(dictionary=True)


    # 1️⃣ Number of active subjects
    cur.execute("""
        SELECT COUNT(*) AS num_subjects
        FROM enrollments
        WHERE student_id = %s
    """, (student_id,))
    num_subjects = cur.fetchone()["num_subjects"]

    # 2️⃣ Today's study hours
    today = date.today()
    cur.execute("""
        SELECT COALESCE(SUM(hours_spent),0) AS today_hours
        FROM analytics
        WHERE student_id = %s AND study_date = %s
    """, (student_id, today))
    today_hours = cur.fetchone()["today_hours"]

    # 3️⃣ Focus score (% completed study plans)
    cur.execute("""
        SELECT 
            (SELECT COUNT(*) FROM study_plans WHERE student_id=%s AND completed=1) AS completed,
            (SELECT COUNT(*) FROM study_plans WHERE student_id=%s) AS total
    """, (student_id, student_id))
    row = cur.fetchone()
    focus_score = int((row["completed"] / row["total"] * 100) if row["total"] > 0 else 0)

    # 4️⃣ Day streak (consecutive days with study hours)
    streak = 0
    for i in range(30):  # check last 30 days
        day = today - timedelta(days=i)
        cur.execute("""
            SELECT COUNT(*) AS hours
            FROM analytics
            WHERE student_id=%s AND study_date=%s AND hours_spent>0
        """, (student_id, day))
        if cur.fetchone()["hours"] > 0:
            streak += 1
        else:
            break

    # 5️⃣ Study plan for today (optional)
    cur.execute("""
        SELECT sp.plan_id, s.subject_name, sp.topic, sp.day_number, sp.completed
        FROM study_plans sp
        JOIN subjects s ON sp.subject_id = s.subject_id
        WHERE sp.student_id = %s
        ORDER BY sp.completed, sp.day_number
        LIMIT 5
    """, (student_id,))
    today_plan = cur.fetchall()


    # 6️⃣ Subject progress overview
    cur.execute("""
        SELECT 
            s.subject_id,
            s.subject_name,
            SUM(CASE WHEN sp.completed = TRUE THEN 1 ELSE 0 END) AS completed_count,
            COUNT(sp.plan_id) AS total_count
        FROM enrollments e
        JOIN subjects s ON e.subject_id = s.subject_id
        LEFT JOIN study_plans sp ON sp.subject_id = e.subject_id AND sp.student_id = e.student_id
        WHERE e.student_id = %s
        GROUP BY s.subject_id, s.subject_name
    """, (student_id,))
    subject_progress = []
    for row in cur.fetchall():
        total = row["total_count"] or 0
        completed = row["completed_count"] or 0
        progress = int((completed / total * 100) if total > 0 else 0)
        subject_progress.append({
            "subject_id": row["subject_id"],
            "subject_name": row["subject_name"],
            "progress": progress
        })

    cur.close()
    conn.close()

    return jsonify({
        "numSubjects": num_subjects,
        "todayStudyTime": f"{today_hours}h",
        "focusScore": f"{focus_score}%",
        "dayStreak": streak,
        "todayPlan": today_plan,
        "subjectProgress": subject_progress
    })

@app.route("/register")
def register():
    return render_template("register.html")

@app.route("/register_submit", methods=["POST"])
def register_submit():
    name = request.form.get("name")
    email = request.form.get("email")
    password = request.form.get("password")

    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute(
            "INSERT INTO students (student_name, student_email, student_password) VALUES (%s,%s,%s)",
            (name, email, password)
        )
        conn.commit()
    except sqlite3.IntegrityError as e:
        conn.close()
        return f"Error: {str(e)}"
    cur.close()
    conn.close()
    return redirect(url_for("gotoLogin"))

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("gotoLogin"))


@app.route("/profile")
def profile():
    if "user" not in session:
        return redirect(url_for("gotoLogin"))
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT student_name, student_email FROM students WHERE student_id = %s",
        (session["student_id"],)
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    return render_template(
        "profile.html",
        user=session["user"],
        student_name=(row and row.get("student_name")) or session["user"].split("@")[0]
    )


@app.route("/dashboard")
def dashboard():
    if "user" not in session:
        return redirect(url_for("gotoLogin"))
    return render_template("dashboard.html", user=session["user"])

@app.route("/subjects")
def subjects():
    if "user" not in session:
        return redirect(url_for("gotoLogin"))

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    cur.execute("SELECT * FROM subjects")  # make sure 'subject_id' column exists
    subjects_list = cur.fetchall()
    cur.close()
    conn.close()

    return render_template("subjects.html", user=session["user"], subjects=subjects_list)


# ---------- SUBJECT CRUD ----------
@app.route("/api/subjects", methods=["GET", "POST"])
def api_subjects():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    if request.method == "GET":
        cur.execute("SELECT subject_id, subject_name FROM subjects ORDER BY subject_name")
        rows = cur.fetchall()
        cur.close()
        conn.close()
        return jsonify(rows)

    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        name = (data.get("subject_name") or "").strip()
        if not name:
            cur.close()
            conn.close()
            return jsonify({"error": "Subject name is required"}), 400
        try:
            cur.execute("INSERT INTO subjects (subject_name) VALUES (%s)", (name,))
            conn.commit()
            new_id = cur.lastrowid
            cur.close()
            conn.close()
            return jsonify({"subject_id": new_id, "subject_name": name}), 201
        except sqlite3.IntegrityError:
            conn.rollback()
            cur.close()
            conn.close()
            return jsonify({"error": "Subject already exists"}), 400


@app.route("/api/subjects/<int:subject_id>", methods=["PUT", "DELETE"])
def api_subject_detail(subject_id):
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    if request.method == "PUT":
        data = request.get_json(silent=True) or {}
        name = (data.get("subject_name") or "").strip()
        if not name:
            cur.close()
            conn.close()
            return jsonify({"error": "Subject name is required"}), 400
        cur.execute("UPDATE subjects SET subject_name=%s WHERE subject_id=%s", (name, subject_id))
        conn.commit()
        if cur.rowcount == 0:
            cur.close()
            conn.close()
            return jsonify({"error": "Subject not found"}), 404
        cur.close()
        conn.close()
        return jsonify({"subject_id": subject_id, "subject_name": name})

    if request.method == "DELETE":
        cur.execute("DELETE FROM subjects WHERE subject_id=%s", (subject_id,))
        conn.commit()
        if cur.rowcount == 0:
            cur.close()
            conn.close()
            return jsonify({"error": "Subject not found"}), 404
        cur.close()
        conn.close()
        return jsonify({"message": "Subject deleted"})


@app.route("/api/subjects/<int:subject_id>/curriculum")
def api_subject_curriculum(subject_id):
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT plan_id, day_number, topic, youtube_link, duration_type FROM master_plans WHERE subject_id=%s ORDER BY duration_type, day_number",
        (subject_id,)
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)


@app.route("/api/subjects/<int:subject_id>/curriculum", methods=["POST"])
def api_subject_curriculum_add(subject_id):
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    day_number = data.get("day_number", 1)
    topic = (data.get("topic") or "").strip()
    youtube_link = (data.get("youtube_link") or "").strip()
    duration_type = data.get("duration_type", "2_weeks")
    if not topic:
        return jsonify({"error": "Topic is required"}), 400
    valid_durations = {"2_weeks", "1_month", "3_months"}
    if duration_type not in valid_durations:
        duration_type = "2_weeks"
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO master_plans (subject_id, day_number, topic, youtube_link, duration_type) VALUES (%s, %s, %s, %s, %s)",
        (subject_id, int(day_number), topic, youtube_link, duration_type)
    )
    conn.commit()
    plan_id = cur.lastrowid
    cur.close()
    conn.close()
    return jsonify({"plan_id": plan_id, "day_number": day_number, "topic": topic, "youtube_link": youtube_link, "duration_type": duration_type}), 201


@app.route("/api/curriculum/<int:plan_id>", methods=["PUT", "DELETE"])
def api_curriculum_detail(plan_id):
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    if request.method == "PUT":
        data = request.get_json(silent=True) or {}
        topic = (data.get("topic") or "").strip()
        youtube_link = (data.get("youtube_link") or "").strip()
        day_number = data.get("day_number")
        duration_type = data.get("duration_type")
        if not topic:
            cur.close()
            conn.close()
            return jsonify({"error": "Topic is required"}), 400
        updates = ["topic=%s", "youtube_link=%s"]
        params = [topic, youtube_link]
        if day_number is not None:
            updates.append("day_number=%s")
            params.append(int(day_number))
        if duration_type in {"2_weeks", "1_month", "3_months"}:
            updates.append("duration_type=%s")
            params.append(duration_type)
        params.append(plan_id)
        cur.execute(f"UPDATE master_plans SET {', '.join(updates)} WHERE plan_id=%s", params)
        conn.commit()
        if cur.rowcount == 0:
            cur.close()
            conn.close()
            return jsonify({"error": "Curriculum item not found"}), 404
        cur.close()
        conn.close()
        return jsonify({"message": "Updated"})

    if request.method == "DELETE":
        cur.execute("DELETE FROM master_plans WHERE plan_id=%s", (plan_id,))
        conn.commit()
        if cur.rowcount == 0:
            cur.close()
            conn.close()
            return jsonify({"error": "Curriculum item not found"}), 404
        cur.close()
        conn.close()
        return jsonify({"message": "Deleted"})


# ---------- ENROLL ROUTE ----------
@app.route("/enroll", methods=["POST"])
def enroll():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json(silent=True) or {}

    subject_id = data.get("subject_id")
    duration = data.get("duration")

    if subject_id is None or duration is None:
        return jsonify({"error": "Missing subject_id or duration"}), 400

    try:
        subject_id = int(subject_id)
    except ValueError:
        return jsonify({"error": "Invalid subject_id"}), 400

    valid_durations = {"2_weeks", "1_month", "3_months"}
    if duration not in valid_durations:
        return jsonify({"error": "Invalid duration"}), 400

    student_id = session["student_id"]

    conn = get_db()
    cur = conn.cursor(dictionary=True)


    # Check if already enrolled
    cur.execute(
        "SELECT * FROM enrollments WHERE student_id=%s AND subject_id=%s",
        (student_id, subject_id)
    )
    if cur.fetchone():
        cur.close()
        conn.close()
        return jsonify({"message": "Already enrolled"}), 200

    # Insert into enrollments
    cur.execute(
        "INSERT INTO enrollments (student_id, subject_id, duration_type) VALUES (%s, %s, %s)",
        (student_id, subject_id, duration)
    )

    # Insert study plans from master_plans (if any exist for this subject/duration)
    cur.execute("""
    INSERT INTO study_plans (student_id, subject_id, day_number, topic, youtube_link, duration_type)
    SELECT %s, subject_id, day_number, topic, youtube_link, duration_type
    FROM master_plans
    WHERE subject_id=%s AND duration_type=%s
    """, (student_id, subject_id, duration))

    # Enrollment succeeds even if no curriculum yet; planner will show empty until curriculum is added
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Enrolled successfully"})

@app.route("/planner")
def planner():
    if "user" not in session:
        return redirect(url_for("gotoLogin"))
    return render_template("planner.html")

@app.route("/api/planner-data")
def planner_data():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401

    student_id = session["student_id"]

    conn = get_db()
    cur = conn.cursor(dictionary=True)


    # Get first enrolled subject (for simplicity)
    cur.execute("SELECT subject_id FROM enrollments WHERE student_id=%s LIMIT 1", (student_id,))
    enrollment = cur.fetchone()
    if not enrollment:
        return jsonify({"subject": "None", "progress": 0, "plans": []})

    subject_id = enrollment["subject_id"]

    # Fetch study plans
    cur.execute(
        "SELECT * FROM study_plans WHERE student_id=%s AND subject_id=%s ORDER BY day_number",
        (student_id, subject_id)
    )
    plans = cur.fetchall()

    completed = sum(1 for p in plans if p.get("completed"))
    total = len(plans)
    progress = int((completed / total) * 100) if total > 0 else 0

    cur.execute("SELECT subject_name FROM subjects WHERE subject_id=%s", (subject_id,))
    subject = cur.fetchone()["subject_name"]

    cur.close()
    conn.close()

    return jsonify({
        "subject": subject,
        "progress": progress,
        "plans": plans
    })

@app.route("/api/planner-data-all")
def planner_data_all():
    if "user" not in session:
        return jsonify([])

    student_id = session["student_id"]
    conn = get_db()
    cur = conn.cursor(dictionary=True)


    # Get all enrolled subjects
    cur.execute("SELECT e.subject_id, s.subject_name FROM enrollments e JOIN subjects s ON e.subject_id=s.subject_id WHERE e.student_id=%s", (student_id,))
    subjects = cur.fetchall()

    result = []
    for subj in subjects:
        cur.execute("SELECT * FROM study_plans WHERE student_id=%s AND subject_id=%s ORDER BY day_number", (student_id, subj["subject_id"]))
        plans = cur.fetchall()
        completed = sum(1 for p in plans if p["completed"])
        total = len(plans)
        progress = int((completed/total)*100) if total>0 else 0
        subj["plans"] = plans
        subj["progress"] = progress
        result.append(subj)

    cur.close()
    conn.close()
    return jsonify(result)


@app.route("/unenroll", methods=["POST"])
def unenroll():
    if "user" not in session:
        return jsonify({"error":"Unauthorized"}), 401

    data = request.get_json() or {}
    subject_id = data.get("subject_id")

    if not subject_id:
        return jsonify({"error":"Missing subject_id"}), 400

    student_id = session["student_id"]

    conn = get_db()
    cur = conn.cursor()


    cur.execute("DELETE FROM enrollments WHERE student_id=%s AND subject_id=%s", (student_id, subject_id))
   
    cur.execute("DELETE FROM study_plans WHERE student_id=%s AND subject_id=%s", (student_id, subject_id))

    conn.commit()
    cur.close()
    conn.close()

    return jsonify({"message":"You have successfully unenrolled from the subject"})


@app.route("/mark-complete", methods=["POST"])
def mark_complete():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401

    data = request.get_json() or {}
    plan_id = data.get("plan_id")

    if plan_id is None:
        return jsonify({"error": "Missing plan_id"}), 400

    try:
        plan_id = int(plan_id)
    except ValueError:
        return jsonify({"error": "Invalid plan_id"}), 400

    conn = get_db()
    cur = conn.cursor()

    cur.execute("UPDATE study_plans SET completed=1 WHERE plan_id=%s AND student_id=%s", (plan_id, session["student_id"]))
    if cur.rowcount > 0:
        today = date.today()
        cur.execute(
            "INSERT INTO analytics (student_id, study_date, hours_spent) VALUES (%s, %s, 1)",
            (session["student_id"], today)
        )
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Updated"})

@app.route("/analytics")
def analytics():
    if "user" not in session:
        return redirect(url_for("gotoLogin"))
    return render_template("analytics.html", user=session["user"])


@app.route("/api/analytics-data")
def api_analytics_data():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    from api.analytics import get_analytics_data
    data = get_analytics_data(get_db, session["student_id"])
    return jsonify(data)


@app.route("/api/log-hours", methods=["POST"])
def api_log_hours():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    data = request.get_json(silent=True) or {}
    hours = data.get("hours", 1)
    try:
        hours = max(0, min(24, int(hours)))
    except (TypeError, ValueError):
        hours = 1
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO analytics (student_id, study_date, hours_spent) VALUES (%s, %s, %s)",
        (session["student_id"], date.today(), hours)
    )
    conn.commit()
    cur.close()
    conn.close()
    return jsonify({"message": "Hours logged"})

@app.route("/aichat")
def aichat():
    if "user" not in session:
        return redirect(url_for("gotoLogin"))
    return render_template("aichat.html", user=session["user"])


@app.route("/api/chat-history")
def api_chat_history():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    student_id = session.get("student_id")
    history = _load_chat_history(student_id)
    return jsonify({"messages": [{"role": h["role"], "content": h["parts"][0]} for h in history]})


@app.route("/api/aichat-clear", methods=["POST"])
def api_aichat_clear():
    if "user" not in session:
        return jsonify({"error": "Unauthorized"}), 401
    student_id = session.get("student_id")
    _clear_chat_db(student_id)
    return jsonify({"message": "Chat cleared"})


@app.route("/api/aichat", methods=["POST"])
def api_aichat():
    try:
        if "user" not in session:
            return jsonify({"error": "Unauthorized"}), 401

        data = request.get_json(silent=True) or {}
        prompt = (data.get("message") or "").strip()

        if not prompt:
            return jsonify({"error": "Message is required"}), 400

        if not GEMINI_API_KEY:
            return jsonify({
                "error": "Gemini API key not configured.",
                "details": "Set GEMINI_API_KEY environment variable or add it to app config."
            }), 500

        if genai is None:
            return jsonify({
                "error": "Gemini library not installed.",
                "details": "Run: pip install google-generativeai"
            }), 500

        model = get_gemini_model()
        if model is None:
            return jsonify({"error": "Gemini model could not be loaded."}), 500

        student_id = session.get("student_id")
        history = _load_chat_history(student_id)

        history_list = [
            Content(role=h["role"], parts=[Part(text=h["parts"][0])])
            for h in history
        ] if Content and Part else []

        max_retries = 2
        for attempt in range(max_retries + 1):
            try:
                chat = model.start_chat(history=history_list)
                response = chat.send_message(prompt)
                reply = getattr(response, "text", None)
                if not reply:
                    reply = "I couldn't generate a response. Please try again."

                if student_id is not None:
                    _save_chat_message(student_id, "user", prompt)
                    _save_chat_message(student_id, "model", reply)
                _log_chat_message(student_id)

                return jsonify({"reply": reply})
            except Exception as gen_exc:
                err = str(gen_exc)
                if "429" in err or "quota" in err.lower() or "ResourceExhausted" in err:
                    if attempt < max_retries:
                        time.sleep(12)
                        continue
                    return jsonify({
                        "error": "API quota exceeded. Please wait a minute and try again.",
                        "details": "Try GEMINI_MODEL=gemini-2.5-flash-lite for higher limits, or enable billing at Google AI."
                    }), 429
                raise
    except Exception as exc:
        err = str(exc)
        if "API_KEY" in err or "API key" in err or "401" in err:
            return jsonify({
                "error": "Invalid or missing Gemini API key.",
                "details": "Get a key at https://aistudio.google.com/apikey and set GEMINI_API_KEY."
            }), 500
        if "404" in err or "not found" in err.lower():
            return jsonify({
                "error": "Gemini model not found. Try GEMINI_MODEL=gemini-1.5-flash or gemini-2.0-flash",
                "details": err
            }), 500
        return jsonify({"error": "AI request failed", "details": err}), 500

if __name__ == "__main__":
    init_db()
    app.run(port=5959, debug=True)
