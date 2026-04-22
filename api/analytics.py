"""Analytics API - builds real data from study_plans, enrollments, and analytics tables."""

from datetime import date, timedelta


def get_analytics_data(get_db, student_id):
    """
    Fetch and aggregate analytics for the given student.
    Returns dict with: learningOverview, performance, skillRadar, studyTime, recentExercises
    """
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    today = date.today()

    # 1. Learning Overview - hours per day for last 14 days
    learning_labels = []
    hours_data = []
    for i in range(13, -1, -1):
        d = today - timedelta(days=i)
        learning_labels.append(d.strftime("%m/%d"))
        cur.execute("""
            SELECT COALESCE(SUM(hours_spent), 0) AS h
            FROM analytics
            WHERE student_id = %s AND study_date = %s
        """, (student_id, d))
        hours_data.append(cur.fetchone()["h"])

    # Tasks completed vs total
    cur.execute("""
        SELECT
            (SELECT COUNT(*) FROM study_plans WHERE student_id = %s AND completed = 1) AS completed,
            (SELECT COUNT(*) FROM study_plans WHERE student_id = %s) AS total
    """, (student_id, student_id))
    task_row = cur.fetchone()
    tasks_completed = task_row["completed"] or 0
    total_tasks = task_row["total"] or 1
    total_hours = sum(hours_data)

    # 2. Performance (donut) - completed vs remaining
    performance = {
        "completedTasks": tasks_completed,
        "totalTasks": total_tasks,
        "completionRate": int((tasks_completed / total_tasks) * 100) if total_tasks > 0 else 0,
    }

    # 3. Skill radar - subject progress (top 6 subjects)
    cur.execute("""
        SELECT s.subject_id, s.subject_name,
            SUM(CASE WHEN sp.completed = 1 THEN 1 ELSE 0 END) AS completed,
            COUNT(sp.plan_id) AS total
        FROM enrollments e
        JOIN subjects s ON e.subject_id = s.subject_id
        LEFT JOIN study_plans sp ON sp.subject_id = e.subject_id AND sp.student_id = e.student_id
        WHERE e.student_id = %s
        GROUP BY s.subject_id, s.subject_name
    """, (student_id,))
    skill_rows = cur.fetchall()
    skill_radar = []
    for row in skill_rows:
        total = row["total"] or 0
        completed = row["completed"] or 0
        progress = int((completed / total) * 100) if total > 0 else 0
        skill_radar.append({
            "subject": row["subject_name"][:12],
            "progress": progress,
        })

    # 4. Study time - last 7 days (bar chart)
    study_labels = []
    study_hours = []
    day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        study_labels.append(day_names[d.weekday()])
        cur.execute("""
            SELECT COALESCE(SUM(hours_spent), 0) AS h
            FROM analytics WHERE student_id = %s AND study_date = %s
        """, (student_id, d))
        study_hours.append(cur.fetchone()["h"])

    best_day_idx = max(range(len(study_hours)), key=lambda i: study_hours[i]) if study_hours else 0
    worst_day_idx = min(range(len(study_hours)), key=lambda i: study_hours[i]) if study_hours else 0

    # 5. Recent exercises - completed topics
    cur.execute("""
        SELECT sp.topic, s.subject_name
        FROM study_plans sp
        JOIN subjects s ON sp.subject_id = s.subject_id
        WHERE sp.student_id = %s AND sp.completed = 1
        ORDER BY sp.plan_id DESC LIMIT 5
    """, (student_id,))
    recent_exercises = cur.fetchall()

    # 6. Chat stats - AI messages per day (last 7 days)
    chat_labels = []
    chat_messages = []
    week_total = 0
    today_messages = 0
    try:
        for i in range(6, -1, -1):
            d = today - timedelta(days=i)
            chat_labels.append(day_names[d.weekday()])
            cur.execute("""
                SELECT COALESCE(messages_count, 0) AS c
                FROM ai_chat_log WHERE student_id = %s AND log_date = %s
            """, (student_id, d))
            row = cur.fetchone()
            c = row["c"] if row else 0
            chat_messages.append(c)
            week_total += c
            if i == 0:
                today_messages = c
    except Exception:
        chat_labels = day_names
        chat_messages = [0] * 7
        today_messages = 0
        week_total = 0

    cur.close()
    conn.close()

    return {
        "learningOverview": {
            "labels": learning_labels,
            "hoursData": hours_data,
            "tasksCompleted": tasks_completed,
            "totalHours": total_hours,
        },
        "performance": performance,
        "skillRadar": skill_radar,
        "studyTime": {
            "labels": study_labels,
            "hours": study_hours,
            "bestDay": study_labels[best_day_idx],
            "worstDay": study_labels[worst_day_idx],
        },
        "chatStats": {
            "labels": chat_labels,
            "messages": chat_messages,
            "todayMessages": today_messages,
            "weekTotal": week_total,
        },
        "recentExercises": recent_exercises,
    }
