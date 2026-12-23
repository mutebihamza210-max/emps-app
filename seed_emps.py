import app as app_module
from werkzeug.security import generate_password_hash
from datetime import date, timedelta

app_module.init_db()
conn = app_module.get_db()

if conn.execute("SELECT COUNT(*) FROM pupils").fetchone()[0] == 0:
    demo_pupils = [
        ("EMPS/2026/001", "Amina Nakato", "P.4 Blue", "Mr. Nakato", "0700123456", "pupil123", 800000),
        ("EMPS/2026/002", "Brian Ssemwanga", "P.5 Green", "Mrs. Ssemwanga", "0770987654", "pupil123", 900000),
    ]
    for code, name, cls, pname, pphone, pw, fees in demo_pupils:
        conn.execute(
            """INSERT INTO pupils
               (pupil_code, full_name, class_name, parent_name, parent_phone, password_hash, total_fees)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (code, name, cls, pname, pphone, generate_password_hash(pw), fees),
        )
    conn.commit()

    pid = conn.execute("SELECT id FROM pupils WHERE pupil_code='EMPS/2026/001'").fetchone()["id"]
    conn.execute(
        """INSERT INTO fee_payments (pupil_id, amount, date, term, method, receipt_no, recorded_by)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (pid, 400000, date.today().isoformat(), "Term 1", "Mobile Money", "EMPS-RCP-001", "Bursar"),
    )

    subjects = conn.execute("SELECT id, name FROM subjects").fetchall()
    marks = {
        "Mathematics": 82, "English": 76, "Science": 79,
        "Social Studies": 74, "Religious Education": 85, "Computer Studies": 88,
    }
    for sub in subjects:
        if sub["name"] in marks:
            m = marks[sub["name"]]
            g = app_module.grade_from_marks(m)
            conn.execute(
                """INSERT INTO results (pupil_id, subject_id, term, exam_type, marks, grade, remarks)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (pid, sub["id"], "Term 1", "End of Term", m, g, app_module.GRADE_REMARKS.get(g, "")),
            )

    d1 = (date.today() + timedelta(days=7)).isoformat()
    d2 = (date.today() + timedelta(days=21)).isoformat()
    conn.executemany(
        "INSERT INTO events (title, event_date, event_time, venue, description) VALUES (?, ?, ?, ?, ?)",
        [
            ("Parents Visitation Day", d1, "09:00 AM", "School Grounds", "Meet teachers and check pupil progress."),
            ("End of Term Exams", d2, "08:00 AM", "Classrooms", "Term 1 final assessments."),
        ],
    )

conn.commit()
conn.close()
print("EMPS demo data seeded successfully.")