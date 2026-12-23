from flask import (
    Flask, render_template, request, redirect, url_for,
    flash, session, Response
)
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
from datetime import date, datetime

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "emps-mobile-secret-key")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_NAME = os.path.join(BASE_DIR, "emps.db")

ALLOWED_BG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
SYSTEM_ICONS = {
    "logo.png",
    "favicon.png",
    "apple-touch-icon.png",
    "icon-192.png",
    "icon-512.png",
}


def get_wallpaper_images():
    """Return all image files in static/ except system icons."""
    static_dir = os.path.join(BASE_DIR, "static")
    if not os.path.isdir(static_dir):
        return []
    images = []
    for filename in sorted(os.listdir(static_dir)):
        ext = os.path.splitext(filename)[1].lower()
        if ext in ALLOWED_BG_EXT and filename.lower() not in SYSTEM_ICONS:
            images.append(filename)
    return images

SCHOOL_NAME = "English Medium Nursery & Primary School"
SCHOOL_SHORT = "EMPS"
SCHOOL_MOTTO = "We Embrace Victory"
SCHOOL_CONTACT = "Kasangombe LC1 Wakiso, Uganda · Tel: +256 702 351 165"

GRADE_REMARKS = {
    "A": "Distinction",
    "B": "Very Good",
    "C": "Good",
    "D": "Fair",
    "E": "Needs Improvement",
    "F": "Below Average",
}


@app.context_processor
def inject_school():
    return dict(
        school_name=SCHOOL_NAME,
        school_short=SCHOOL_SHORT,
        school_motto=SCHOOL_MOTTO,
        school_contact=SCHOOL_CONTACT,
        wallpapers=get_wallpaper_images(),
    )

@app.template_filter("ugx")
def ugx_filter(value):
    return f"UGX {int(value):,}"


# ---------------- Database ----------------

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS pupils (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        pupil_code    TEXT NOT NULL UNIQUE,
        full_name     TEXT NOT NULL,
        class_name    TEXT NOT NULL,
        parent_name   TEXT DEFAULT '',
        parent_phone  TEXT DEFAULT '',
        password_hash TEXT NOT NULL,
        total_fees    INTEGER NOT NULL DEFAULT 0,
        created_at    TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS fee_payments (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        pupil_id    INTEGER NOT NULL,
        amount      INTEGER NOT NULL CHECK(amount > 0),
        date        TEXT NOT NULL,
        term        TEXT DEFAULT 'Term 1',
        method      TEXT DEFAULT 'Cash',
        receipt_no  TEXT DEFAULT '',
        note        TEXT DEFAULT '',
        recorded_by TEXT DEFAULT 'Bursar',
        FOREIGN KEY(pupil_id) REFERENCES pupils(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS subjects (
        id   INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        code TEXT DEFAULT ''
    );

    CREATE TABLE IF NOT EXISTS results (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        pupil_id    INTEGER NOT NULL,
        subject_id  INTEGER NOT NULL,
        term        TEXT NOT NULL,
        exam_type   TEXT DEFAULT 'End of Term',
        marks       INTEGER NOT NULL CHECK(marks BETWEEN 0 AND 100),
        grade       TEXT DEFAULT '',
        remarks     TEXT DEFAULT '',
        recorded_on TEXT DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY(pupil_id) REFERENCES pupils(id) ON DELETE CASCADE,
        FOREIGN KEY(subject_id) REFERENCES subjects(id)
    );

    CREATE TABLE IF NOT EXISTS events (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        title       TEXT NOT NULL,
        event_date  TEXT NOT NULL,
        event_time  TEXT DEFAULT '',
        venue       TEXT DEFAULT '',
        description TEXT DEFAULT '',
        created_at  TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS staff_users (
        id            INTEGER PRIMARY KEY AUTOINCREMENT,
        username      TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        full_name     TEXT DEFAULT 'Admin',
        role          TEXT DEFAULT 'admin'
    );
    """)

    # Seed subjects for Primary School
    if conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO subjects (name, code) VALUES (?, ?)",
            [
                ("Mathematics", "MTC"),
                ("English", "ENG"),
                ("Science", "SCI"),
                ("Social Studies", "SST"),
                ("Religious Education", "RE"),
                ("Computer Studies", "ICT"),
                ("Local Language", "LUG"),
            ],
        )

    # Seed default admin
    if conn.execute("SELECT COUNT(*) FROM staff_users").fetchone()[0] == 0:
        conn.execute(
            "INSERT INTO staff_users (username, password_hash, full_name, role) VALUES (?, ?, ?, 'admin')",
            ("admin", generate_password_hash("admin123"), "School Admin"),
        )

    conn.commit()
    conn.close()


def grade_from_marks(marks):
    if marks >= 80:
        return "A"
    if marks >= 70:
        return "B"
    if marks >= 60:
        return "C"
    if marks >= 50:
        return "D"
    if marks >= 40:
        return "E"
    return "F"


def get_pupil_summary(conn, pupil_id):
    pupil = conn.execute("SELECT * FROM pupils WHERE id = ?", (pupil_id,)).fetchone()
    if not pupil:
        return None
    paid = conn.execute(
        "SELECT COALESCE(SUM(amount),0) FROM fee_payments WHERE pupil_id = ?",
        (pupil_id,),
    ).fetchone()[0]
    return {
        "pupil": pupil,
        "total_fees": pupil["total_fees"],
        "paid": paid,
        "remaining": pupil["total_fees"] - paid,
        "credit": max(0, paid - pupil["total_fees"]),
    }


# ---------------- Auth Guards ----------------

@app.before_request
def guard():
    allowed = {"pupil_login", "admin_login", "static"}
    if request.endpoint in allowed or request.endpoint is None:
        return

    admin_only = {
        "admin_dashboard", "admin_logout",
        "admin_add_result", "admin_delete_result",
        "admin_add_payment", "admin_add_pupil",
        "admin_add_event", "admin_delete_event",
    }
    pupil_only = {
        "dashboard", "results", "fees", "calendar",
        "change_password", "logout",
    }

    if request.endpoint in admin_only:
        if not session.get("admin_id"):
            return redirect(url_for("admin_login"))
        return

    if request.endpoint in pupil_only:
        if not session.get("pupil_id"):
            return redirect(url_for("pupil_login"))
        return


# ---------------- Pupil / Parent Login ----------------

@app.route("/", methods=["GET"])
def root():
    if session.get("pupil_id"):
        return redirect(url_for("dashboard"))
    if session.get("admin_id"):
        return redirect(url_for("admin_dashboard"))
    return redirect(url_for("pupil_login"))




@app.route("/login", methods=["GET", "POST"])
def pupil_login():
    # When opening the login page normally (GET), clear any old session
    # so the login screen always comes first.
    if request.method == "GET":
        session.clear()

    if request.method == "POST":
        code = request.form.get("pupil_code", "").strip().upper()
        password = request.form.get("password", "")
        conn = get_db()
        pupil = conn.execute(
            "SELECT * FROM pupils WHERE UPPER(pupil_code) = ?", (code,)
        ).fetchone()
        conn.close()

        if pupil and check_password_hash(pupil["password_hash"], password):
            session["pupil_id"] = pupil["id"]
            session["pupil_name"] = pupil["full_name"]
            session["pupil_code"] = pupil["pupil_code"]
            flash(f"Welcome, {pupil['full_name']}!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid Pupil Code or Password.", "error")

    return render_template("login.html")

@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Logged out successfully.", "success")
    return redirect(url_for("pupil_login"))


@app.route("/change-password", methods=["GET", "POST"])
def change_password():
    conn = get_db()
    pupil = conn.execute("SELECT * FROM pupils WHERE id = ?", (session["pupil_id"],)).fetchone()

    if request.method == "POST":
        current = request.form.get("current", "")
        new_pw = request.form.get("new", "")
        confirm = request.form.get("confirm", "")

        if len(new_pw) < 6:
            conn.close()
            flash("New password must be at least 6 characters.", "error")
            return redirect(url_for("change_password"))
        if new_pw != confirm:
            conn.close()
            flash("Passwords do not match.", "error")
            return redirect(url_for("change_password"))
        if not check_password_hash(pupil["password_hash"], current):
            conn.close()
            flash("Current password is incorrect.", "error")
            return redirect(url_for("change_password"))

        conn.execute(
            "UPDATE pupils SET password_hash = ? WHERE id = ?",
            (generate_password_hash(new_pw), pupil["id"]),
        )
        conn.commit()
        conn.close()
        flash("Password changed successfully.", "success")
        return redirect(url_for("dashboard"))

    conn.close()
    return render_template("change_password.html")


# ---------------- Pupil Pages ----------------

@app.route("/dashboard")
def dashboard():
    conn = get_db()
    summary = get_pupil_summary(conn, session["pupil_id"])
    term_row = conn.execute(
        "SELECT term FROM results WHERE pupil_id = ? ORDER BY id DESC LIMIT 1",
        (session["pupil_id"],),
    ).fetchone()
    latest_term = term_row["term"] if term_row else "Term 1"

    events = conn.execute(
        "SELECT * FROM events WHERE event_date >= ? ORDER BY event_date ASC LIMIT 5",
        (date.today().isoformat(),),
    ).fetchall()
    conn.close()

    return render_template(
        "dashboard.html",
        fees=summary,
        latest_term=latest_term,
        events=events,
    )


@app.route("/results")
def results():
    conn = get_db()
    summary = get_pupil_summary(conn, session["pupil_id"])
    terms = [r["term"] for r in conn.execute(
        "SELECT DISTINCT term FROM results WHERE pupil_id = ? ORDER BY term",
        (session["pupil_id"],),
    ).fetchall()]

    term = request.args.get("term", "").strip()
    if not term and terms:
        term = terms[-1]

    rows = conn.execute("""
        SELECT r.*, s.name AS subject_name, s.code AS subject_code
        FROM results r
        JOIN subjects s ON s.id = r.subject_id
        WHERE r.pupil_id = ? AND r.term = ?
        ORDER BY s.id
    """, (session["pupil_id"], term)).fetchall()

    avg = round(sum(r["marks"] for r in rows) / len(rows), 1) if rows else 0
    overall_grade = grade_from_marks(avg) if rows else "—"
    overall_remark = GRADE_REMARKS.get(overall_grade, "No results yet")

    conn.close()
    return render_template(
        "results.html",
        fees=summary,
        results=rows,
        terms=terms,
        selected_term=term,
        average=avg,
        overall_grade=overall_grade,
        overall_remark=overall_remark,
        printed_on=date.today().isoformat(),
    )


@app.route("/fees")
def fees():
    conn = get_db()
    summary = get_pupil_summary(conn, session["pupil_id"])
    payments = conn.execute(
        "SELECT * FROM fee_payments WHERE pupil_id = ? ORDER BY date DESC, id DESC",
        (session["pupil_id"],),
    ).fetchall()
    conn.close()
    return render_template("fees.html", fees=summary, payments=payments)


@app.route("/calendar")
def calendar():
    conn = get_db()
    events = conn.execute(
        "SELECT * FROM events ORDER BY event_date ASC"
    ).fetchall()
    conn.close()
    return render_template("calendar.html", events=events, today=date.today().isoformat())


# ---------------- Admin / Teacher Panel ----------------

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = get_db()
        staff = conn.execute(
            "SELECT * FROM staff_users WHERE username = ?", (username,)
        ).fetchone()
        conn.close()

        if staff and check_password_hash(staff["password_hash"], password):
            session["admin_id"] = staff["id"]
            session["admin_name"] = staff["full_name"]
            flash("Welcome to the Admin / Teacher Panel.", "success")
            return redirect(url_for("admin_dashboard"))
        flash("Invalid admin username or password.", "error")

    return render_template("admin_login.html")


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    for k in ("admin_id", "admin_name"):
        session.pop(k, None)
    flash("Admin logged out.", "success")
    return redirect(url_for("admin_login"))


@app.route("/admin")
def admin_dashboard():
    conn = get_db()
    pupils = conn.execute("SELECT * FROM pupils ORDER BY class_name, full_name").fetchall()
    subjects = conn.execute("SELECT * FROM subjects ORDER BY id").fetchall()
    recent_results = conn.execute("""
        SELECT r.*, p.full_name, p.pupil_code, p.class_name, s.name AS subject_name
        FROM results r
        JOIN pupils p ON p.id = r.pupil_id
        JOIN subjects s ON s.id = r.subject_id
        ORDER BY r.id DESC LIMIT 15
    """).fetchall()
    events = conn.execute("SELECT * FROM events ORDER BY event_date DESC LIMIT 15").fetchall()
    conn.close()
    return render_template(
        "admin.html",
        pupils=pupils,
        subjects=subjects,
        recent_results=recent_results,
        events=events,
        today=date.today().isoformat(),
    )


@app.route("/admin/results/add", methods=["POST"])
def admin_add_result():
    pupil_id = request.form.get("pupil_id", "")
    subject_id = request.form.get("subject_id", "")
    term = request.form.get("term", "Term 1").strip()
    exam_type = request.form.get("exam_type", "End of Term").strip()
    marks_raw = request.form.get("marks", "").strip()
    remarks = request.form.get("remarks", "").strip()

    try:
        marks = int(marks_raw)
        if not (0 <= marks <= 100):
            raise ValueError
    except ValueError:
        flash("Marks must be a whole number between 0 and 100.", "error")
        return redirect(url_for("admin_dashboard"))

    grade = grade_from_marks(marks)
    final_remarks = remarks or GRADE_REMARKS.get(grade, "")

    conn = get_db()
    conn.execute(
        """INSERT INTO results (pupil_id, subject_id, term, exam_type, marks, grade, remarks)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (pupil_id, subject_id, term, exam_type, marks, grade, final_remarks),
    )
    conn.commit()
    conn.close()
    flash("Result saved. Pupil can now see it in the mobile app.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/results/<int:rid>/delete", methods=["POST"])
def admin_delete_result(rid):
    conn = get_db()
    conn.execute("DELETE FROM results WHERE id = ?", (rid,))
    conn.commit()
    conn.close()
    flash("Result deleted.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/payments/add", methods=["POST"])
def admin_add_payment():
    pupil_id = request.form.get("pupil_id", "")
    amount_raw = request.form.get("amount", "").strip()
    pay_date = request.form.get("date") or date.today().isoformat()
    term = request.form.get("term", "Term 1").strip()
    method = request.form.get("method", "Cash").strip()
    receipt_no = request.form.get("receipt_no", "").strip()

    try:
        amount = int(amount_raw)
        if amount <= 0:
            raise ValueError
    except ValueError:
        flash("Amount must be a positive whole number (UGX).", "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_db()
    conn.execute(
        """INSERT INTO fee_payments (pupil_id, amount, date, term, method, receipt_no, recorded_by)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (pupil_id, amount, pay_date, term, method, receipt_no, session.get("admin_name", "Admin")),
    )
    conn.commit()
    conn.close()
    flash("Fee payment recorded. Pupil balance updated.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/pupils/add", methods=["POST"])
def admin_add_pupil():
    code = request.form.get("pupil_code", "").strip().upper()
    name = request.form.get("full_name", "").strip()
    cls = request.form.get("class_name", "").strip()
    parent_name = request.form.get("parent_name", "").strip()
    parent_phone = request.form.get("parent_phone", "").strip()
    password = request.form.get("password", "").strip() or "pupil123"
    fees_raw = request.form.get("total_fees", "0").strip()

    if not code or not name or not cls:
        flash("Pupil Code, Full Name, and Class are required.", "error")
        return redirect(url_for("admin_dashboard"))

    try:
        total_fees = int(fees_raw)
        if total_fees < 0:
            raise ValueError
    except ValueError:
        flash("Total fees must be a whole number (UGX).", "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_db()
    try:
        conn.execute(
            """INSERT INTO pupils
               (pupil_code, full_name, class_name, parent_name, parent_phone, password_hash, total_fees)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (code, name, cls, parent_name, parent_phone, generate_password_hash(password), total_fees),
        )
        conn.commit()
        flash(f"Pupil added. Login: {code} / {password}", "success")
    except sqlite3.IntegrityError:
        flash(f"Pupil Code '{code}' already exists.", "error")
    conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/events/add", methods=["POST"])
def admin_add_event():
    title = request.form.get("title", "").strip()
    event_date = request.form.get("event_date", "").strip()
    event_time = request.form.get("event_time", "").strip()
    venue = request.form.get("venue", "").strip()
    description = request.form.get("description", "").strip()

    if not title or not event_date:
        flash("Event title and date are required.", "error")
        return redirect(url_for("admin_dashboard"))

    conn = get_db()
    conn.execute(
        "INSERT INTO events (title, event_date, event_time, venue, description) VALUES (?, ?, ?, ?, ?)",
        (title, event_date, event_time, venue, description),
    )
    conn.commit()
    conn.close()
    flash("Event added to school calendar.", "success")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/events/<int:eid>/delete", methods=["POST"])
def admin_delete_event(eid):
    conn = get_db()
    conn.execute("DELETE FROM events WHERE id = ?", (eid,))
    conn.commit()
    conn.close()
    flash("Event deleted.", "success")
    return redirect(url_for("admin_dashboard"))


if __name__ == "__main__":
    init_db()
    port = int(os.environ.get("PORT", 5005))
    app.run(host="0.0.0.0", port=port, debug=True)